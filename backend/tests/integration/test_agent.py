"""The agent's turn, with prepared replies (task 2.14)."""

import json
from datetime import timedelta
from itertools import pairwise
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from structlog.testing import capture_logs

from melio.infra.context import Context, OpenContext, context_opener
from melio.infra.events import EventRecord
from melio.infra.settings import Settings
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.cities import City
from melio.kernel.clock import FixedClock
from melio.kernel.errors import ConflictError, NotFoundError, ValidationFailedError
from melio.main import create_app
from melio.modules import brands
from melio.modules.ai import (
    ActionResults,
    AgentReply,
    CreatorMessage,
    LlmError,
    StopReason,
    SystemNote,
    TextPiece,
    TokenUsage,
)
from melio.modules.ai import agent as agent_module
from melio.modules.ai.agent import (
    MAX_STEPS,
    Agent,
    ConceptSaved,
    TurnDone,
    TurnEvent,
    TurnFailed,
    add_creator_message,
    prepare_retry,
)
from melio.modules.ai.application.agent_context import build_request
from melio.modules.ai.application.conversations import open_conversation, start_conversation
from melio.modules.ai.domain.conversation import (
    AiRun,
    CompleteMark,
    Conversation,
    RefusalMark,
    RunResult,
    StoredItem,
)
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.prompts import CURRENT_VERSION
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.application.profile import accept_privacy_notice, get_profile
from melio.modules.partners.domain.creator import SocialAccount, SocialPlatform

GREEK = {
    "language": "ca",
    "main_cuisine": "Greek",
    "secondary_cuisine": "Mexican",
    "city": "Vic",
}


def save(**concept: Any) -> PreparedReply:
    return PreparedReply(
        actions=(("save_restaurant_concept", {"language": "ca", **concept}),),
        usage=TokenUsage(input_tokens=100, cache_write_tokens=10, output_tokens=20),
    )


@pytest.fixture
def open_context(app: FastAPI) -> OpenContext:
    return context_opener(app.state)


@pytest.fixture
async def conversation(open_context: OpenContext, clock: FixedClock) -> Conversation:
    async with open_context() as ctx:
        account = SocialAccount(SocialPlatform.TIKTOK, "ana")
        new = NewCreator(email="a@example.com", social_account=account, city=City.from_text("BCN"))
        ana = await create_creator(ctx, new, hq_user="marta")
        await accept_privacy_notice(ctx, ana.id, version="v1")
        return (await start_conversation(ctx, ana.id)).conversation


class Chat:
    def __init__(
        self, open_context: OpenContext, conversation: Conversation, storage: LocalFileStorage
    ) -> None:
        self.open_context = open_context
        self.conversation = conversation
        self.fake = FakeLlmProvider()
        self.agent = Agent(open_context=open_context, provider=self.fake, storage=storage)

    async def write(self, text: str) -> None:
        async with self.open_context() as ctx:
            await add_creator_message(
                ctx, self.conversation.id, text, creator_id=self.conversation.creator_id
            )

    async def answer(self, *replies: PreparedReply | LlmError) -> list[TurnEvent]:
        self.fake.prepare(*replies)
        turn = self.agent.answer(self.conversation.id, creator_id=self.conversation.creator_id)
        return [event async for event in turn]

    async def history(self) -> list[StoredItem]:
        async with self.open_context() as ctx:
            found = await ConversationRepository(ctx.session).messages(self.conversation.id)
        return [message.item for message in found]

    async def runs(self) -> list[AiRun]:
        async with self.open_context() as ctx:
            return await ConversationRepository(ctx.session).runs(self.conversation.id)

    async def brand(self) -> brands.Brand:
        async with self.open_context() as ctx:
            c = self.conversation
            return await brands.get_brand(ctx, c.brand_id, creator_id=c.creator_id)


@pytest.fixture
def chat(open_context: OpenContext, conversation: Conversation, storage: LocalFileStorage) -> Chat:
    return Chat(open_context, conversation, storage)


async def assert_no_retry(chat: Chat) -> None:
    c = chat.conversation
    async with chat.open_context() as ctx:
        assert (await open_conversation(ctx, c.id, creator_id=c.creator_id)).is_unanswered is False
        with pytest.raises(ConflictError) as error:
            await prepare_retry(ctx, c.id, creator_id=c.creator_id)
    assert error.value.code == "nothing_to_retry"


def text_of(events: list[TurnEvent]) -> str:
    return "".join(event.text for event in events if isinstance(event, TextPiece))


async def test_a_valid_action_saves_the_concept_and_then_replies(chat: Chat) -> None:
    await chat.write("  a Greek-Mexican place in Vic! ")
    events = await chat.answer(save(**GREEK), PreparedReply(text="Great idea"))

    brand = await chat.brand()
    assert brand.is_fusion
    assert brand.city == City("Vic", "Vic")
    assert brand.original_words == ("a Greek-Mexican place in Vic!",)
    assert events == [ConceptSaved(brand), TextPiece("Great"), TextPiece(" idea"), TurnDone()]

    message, note, call, results, reply = await chat.history()
    assert message == CreatorMessage("  a Greek-Mexican place in Vic! ")  # exactly as written
    assert isinstance(note, SystemNote)
    assert isinstance(call, AgentReply)
    assert call.content[0]["input"] == GREEK
    assert isinstance(results, ActionResults)
    assert reply == AgentReply(({"type": "text", "text": "Great idea"},), text="Great idea")
    # The second call had everything from the first, followed by the action and its result.
    first, second = chat.fake.requests
    assert first.history == (message, note)
    assert second.history == (message, note, call, results)


async def test_an_invalid_cuisine_reaches_the_model_and_saves_nothing(chat: Chat) -> None:
    await chat.write("comida marciana")
    before = await chat.brand()
    events = await chat.answer(save(main_cuisine="Martian"), PreparedReply(text="Hmm"))
    assert events == [TextPiece("Hmm"), TurnDone()]
    assert await chat.brand() == before
    results = chat.fake.requests[1].history[-1]
    assert isinstance(results, ActionResults)
    [result] = results.results
    assert result.is_error
    assert json.loads(result.content)["code"] == "invalid_input"


async def test_the_model_can_correct_its_mistake(chat: Chat) -> None:
    await chat.write("grec")
    await chat.answer(
        save(main_cuisine="Greeek"), save(main_cuisine="Greek"), PreparedReply(text="Fet")
    )
    assert (await chat.brand()).main_cuisine is not None


async def test_the_run_records_tokens_and_cost(chat: Chat, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeLlmProvider, "model", "claude-opus-5-5")
    await chat.write("grec")
    reply = PreparedReply(text="Fet", usage=TokenUsage(cache_read_tokens=110, output_tokens=30))
    await chat.answer(save(**GREEK), reply)
    [run] = await chat.runs()
    assert run.usage == TokenUsage(
        input_tokens=100, cache_write_tokens=10, cache_read_tokens=110, output_tokens=50
    )
    # 100 x $4 + 10 x $5 + 110 x $0.20 + 50 x $20, per million
    assert run.cost_micro_usd == 400 + 50 + 22 + 1000
    assert run.actions == ("save_restaurant_concept",)
    assert (run.model, run.instructions_version) == ("claude-opus-5-5", "brand_builder_v7")
    assert run.result is RunResult.COMPLETED


async def test_text_before_and_after_an_action_is_separated(chat: Chat) -> None:
    await chat.write("grec")
    before = PreparedReply(text="Un moment.", actions=(("save_restaurant_concept", GREEK),))
    events = await chat.answer(before, PreparedReply(text="Fet!"))
    assert text_of(events) == "Un moment.\n\nFet!"


@pytest.mark.parametrize(
    ("reply", "code", "result"),
    [
        (LlmError("Busy"), "ai_unavailable", RunResult.FAILED),
        (LlmError("Key", code="ai_misconfigured"), "ai_misconfigured", RunResult.FAILED),
        (PreparedReply(text=""), "ai_unavailable", RunResult.FAILED),
        (PreparedReply(text="No", stop_reason=StopReason.REFUSED), "ai_refused", RunResult.REFUSED),
        (PreparedReply(text="x", stop_reason=StopReason.OTHER), "ai_unavailable", RunResult.FAILED),
        (
            PreparedReply(text="So", actions=(("x", {}),), stop_reason=StopReason.TOO_LONG),
            "ai_reply_too_long",
            RunResult.TOO_LONG,
        ),
    ],
)
async def test_a_failure_keeps_the_message_and_stores_no_reply(
    chat: Chat, reply: PreparedReply | LlmError, code: str, result: RunResult
) -> None:
    await chat.write("grec")
    before = await chat.history()
    failed = (await chat.answer(reply))[-1]
    assert isinstance(failed, TurnFailed)
    assert failed.code == code
    refused = result is RunResult.REFUSED
    assert failed.can_retry is not refused
    assert await chat.history() == ([*before, RefusalMark()] if refused else before)
    [run] = await chat.runs()
    assert run.result is result


async def test_a_failure_after_the_action_keeps_the_concept(chat: Chat) -> None:
    await chat.write("grec")
    events = await chat.answer(save(**GREEK), LlmError("Busy"))
    assert isinstance(events[-1], TurnFailed)
    assert (await chat.brand()).is_fusion
    [run] = await chat.runs()
    assert run.usage.output_tokens == 20  # the first call is still counted
    # Answering again continues from the saved action.
    assert (await chat.answer(PreparedReply(text="Fet")))[-1] == TurnDone()
    assert isinstance(chat.fake.requests[-1].history[-1], ActionResults)


async def test_an_empty_ending_after_a_readable_reply_is_not_a_failure(chat: Chat) -> None:
    """The model may write everything before the action and add nothing after it."""
    await chat.write("grec")
    before = PreparedReply(text="Fet! Quin nom?", actions=(("save_restaurant_concept", GREEK),))
    events = await chat.answer(before, PreparedReply(text=""))
    assert text_of(events) == "Fet! Quin nom?"
    assert events[-1] == TurnDone()
    *_, results, mark = await chat.history()  # the empty reply is not stored
    assert isinstance(results, ActionResults)
    assert mark == CompleteMark()
    await assert_no_retry(chat)
    [run] = await chat.runs()
    assert run.result is RunResult.COMPLETED

    await chat.write("Opa")
    assert (await chat.answer(PreparedReply(text="M'agrada")))[-1] == TurnDone()
    sent = chat.fake.requests[-1].history
    assert sent[: len(chat.fake.requests[1].history)] == chat.fake.requests[1].history
    assert CreatorMessage("Opa") in sent


async def test_an_empty_retry_after_a_readable_reply_is_not_a_failure(chat: Chat) -> None:
    await chat.write("grec")
    before = PreparedReply(text="Fet! Quin nom?", actions=(("save_restaurant_concept", GREEK),))
    assert isinstance((await chat.answer(before, LlmError("Busy")))[-1], TurnFailed)
    # It failed after saving the concept, so it can be retried.
    c = chat.conversation
    async with chat.open_context() as ctx:
        assert (await open_conversation(ctx, c.id, creator_id=c.creator_id)).is_unanswered is True
        await prepare_retry(ctx, c.id, creator_id=c.creator_id)
    assert await chat.answer(PreparedReply(text="")) == [TurnDone()]
    await assert_no_retry(chat)


MENU = {"add_dishes": [{"name": f"Dish {number}", "price": 10} for number in range(1, 5)]}


async def test_announcing_the_brand_without_showing_it_can_be_retried(chat: Chat) -> None:
    """The sentence before a full proposal is not the proposal."""
    await chat.write("grec")
    before = PreparedReply(text="Ara et preparo la marca.", actions=(("save_brand_draft", MENU),))
    ending = (await chat.answer(before, PreparedReply(text="")))[-1]
    assert isinstance(ending, TurnFailed)
    assert ending.can_retry
    assert isinstance((await chat.history())[-1], ActionResults)  # not marked as complete
    c = chat.conversation
    async with chat.open_context() as ctx:
        await prepare_retry(ctx, c.id, creator_id=c.creator_id)
    assert (await chat.answer(PreparedReply(text="Dish 1: 10 €")))[-1] == TurnDone()
    assert len((await chat.brand()).dishes) == 4


async def test_a_brand_shown_before_saving_it_is_a_complete_reply(chat: Chat) -> None:
    await chat.write("grec")
    text = "Dish 1, Dish 2, Dish 3, Dish 4. Què canviaries?"
    before = PreparedReply(text=text, actions=(("save_brand_draft", MENU),))
    assert (await chat.answer(before, PreparedReply(text="")))[-1] == TurnDone()
    await assert_no_retry(chat)


async def test_refusals_do_not_forget_a_reply_with_an_empty_ending(chat: Chat) -> None:
    await chat.write("grec")
    before = PreparedReply(text="Fet! Quin nom?", actions=(("save_restaurant_concept", GREEK),))
    await chat.answer(before, PreparedReply(text=""))
    answered = chat.fake.requests[-1].history
    for text in ("something refused", "refused again"):
        await chat.write(text)
        await chat.answer(REFUSED)
    await chat.write("Opa")
    await chat.answer(PreparedReply(text="M'agrada"))
    sent = chat.fake.requests[-1].history
    assert sent[: len(answered)] == answered
    assert [i.text for i in sent if isinstance(i, CreatorMessage)] == ["grec", "Opa"]


async def test_a_city_that_is_too_long_reaches_the_model_as_an_error(chat: Chat) -> None:
    await chat.write("grec")
    await chat.answer(save(main_cuisine="Greek", city="Vic " * 40), PreparedReply(text="Hmm"))
    results = chat.fake.requests[1].history[-1]
    assert isinstance(results, ActionResults)
    assert json.loads(results.results[0].content)["code"] == "city_too_long"
    assert (await chat.brand()).main_cuisine is None


async def test_writing_again_after_a_failure(chat: Chat) -> None:
    await chat.write("Un grec")
    await chat.answer(LlmError("Busy"))
    await chat.write("A Vic")
    await chat.answer(save(**GREEK), PreparedReply(text="Fet"))
    # The provider only accepts a note right before a reply.
    sent = chat.fake.requests[1].history
    assert [type(item) for item in sent] == [CreatorMessage, CreatorMessage, SystemNote]
    assert (await chat.brand()).original_words == ("Un grec\n\nA Vic",)
    # That order never changes afterwards.
    await chat.write("I ara?")
    await chat.answer(PreparedReply(text="Ara el nom"))
    assert chat.fake.requests[-1].history[: len(sent)] == sent


def test_only_the_newest_note_is_sent_before_a_reply(chat: Chat) -> None:
    one, two = SystemNote("1"), SystemNote("2")
    a, b, reply = CreatorMessage("a"), CreatorMessage("b"), AgentReply((), text="r")
    agent = chat.agent
    history = [a, one, b, two, reply, a, one]
    request = build_request(agent.instructions, agent.actions, history)
    assert request.history == (a, b, two, reply, a, one)


async def test_stops_after_too_many_steps(chat: Chat) -> None:
    await chat.write("grec")
    events = await chat.answer(*[save(**GREEK)] * (MAX_STEPS + 1))
    assert events[-1] == TurnFailed(
        "ai_too_many_steps", "The assistant could not finish its reply. Please try again"
    )
    assert len(chat.fake.requests) == MAX_STEPS
    [run] = await chat.runs()
    assert run.result is RunResult.TOO_MANY_STEPS


async def test_an_unexpected_error_hides_the_cause(
    chat: Chat, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def crash(*_: Any, **__: Any) -> None:
        raise RuntimeError("secret words of the creator")

    await chat.write("grec")
    monkeypatch.setattr(agent_module.brands, "get_brand", crash)
    with capture_logs() as logs:
        events = await chat.answer(save(**GREEK))
    assert events == [TurnFailed("internal_error", "Something went wrong on our side")]
    assert logs[-1]["error"] == "RuntimeError"
    assert "secret" not in repr(logs)
    monkeypatch.undo()
    # Nothing half done: neither the concept nor its action.
    assert (await chat.brand()).main_cuisine is None
    assert len(await chat.history()) == 2


@pytest.mark.parametrize(
    ("text", "code"), [("  \n", "message_empty"), ("a" * 20_001, "message_too_long")]
)
async def test_wrong_messages(chat: Chat, text: str, code: str) -> None:
    with pytest.raises(ValidationFailedError) as error:
        await chat.write(text)
    assert error.value.code == code
    assert await chat.history() == []


async def test_another_creators_conversation(ctx: Context, chat: Chat) -> None:
    with pytest.raises(NotFoundError):
        await add_creator_message(ctx, chat.conversation.id, "Hola", creator_id=UUID(int=1))


async def test_the_first_message_starts_the_conversation(
    chat: Chat, open_context: OpenContext, clock: FixedClock
) -> None:
    async def state() -> tuple[Any, Any, list[EventRecord]]:
        async with open_context() as ctx:
            c = chat.conversation
            found = await ConversationRepository(ctx.session).get(c.id, creator_id=c.creator_id)
            creator = await get_profile(ctx, c.creator_id)
            query = select(EventRecord).where(EventRecord.type == "ConversationStarted")
            events = list(await ctx.session.scalars(query))
        return found.started_at, creator.last_activity_at, events

    assert (await state())[0] is None
    assert (await state())[2] == []  # creating it is not starting it

    with pytest.raises(ValidationFailedError):
        await chat.write(" ")
    assert (await state())[2] == []

    clock.advance(timedelta(days=2))
    first = clock.now()
    await chat.write("Un grec")
    started_at, last_activity_at, [event] = await state()
    assert started_at == last_activity_at == event.occurred_at == first
    assert (event.record_id, event.creator_id) == (
        chat.conversation.id,
        chat.conversation.creator_id,
    )
    assert event.actor_type == "creator"
    assert event.details == {
        "brand_id": str(chat.conversation.brand_id),
        "is_internal_test": False,
    }

    clock.advance(timedelta(days=1))
    await chat.write("A Vic")
    started_at, last_activity_at, events = await state()
    assert (started_at, last_activity_at) == (first, clock.now())
    assert len(events) == 1


async def test_history_is_only_added_to_and_can_be_resumed(
    chat: Chat, open_context: OpenContext, settings: Settings
) -> None:
    await chat.write("Un grec")
    await chat.answer(save(**GREEK), PreparedReply(text="Bona idea"))
    await chat.write("Millor italià")
    await chat.answer(save(main_cuisine="Italian"), PreparedReply(text="D'acord"))

    # The creator comes back later, after the server was started again.
    restarted = create_app(settings)
    try:
        later = Chat(context_opener(restarted.state), chat.conversation, restarted.state.storage)
        await later.write("Ja soc aquí")
        await later.answer(PreparedReply(text="Hola de nou"))
        await later.write("Seguim?")
        await later.answer(PreparedReply(text="Seguim"))
    finally:
        await restarted.state.database.dispose()

    requests = chat.fake.requests + later.fake.requests
    assert len(requests) == 6
    for earlier, following in pairwise(requests):
        assert following.history[: len(earlier.history)] == earlier.history
        assert len(following.history) > len(earlier.history)
        assert (following.instructions, following.actions) == (
            earlier.instructions,
            earlier.actions,
        )

    async with open_context() as ctx:
        c = chat.conversation
        opened = await open_conversation(ctx, c.id, creator_id=c.creator_id)
    assert [m.text for m in opened.messages] == [
        "Un grec", "Bona idea", "Millor italià", "D'acord",
        "Ja soc aquí", "Hola de nou", "Seguim?", "Seguim",
    ]  # fmt: skip


async def test_the_language_follows_each_concept_save(
    chat: Chat, open_context: OpenContext
) -> None:
    async def language() -> str | None:
        async with open_context() as ctx:
            c = chat.conversation
            repository = ConversationRepository(ctx.session)
            return (await repository.get(c.id, creator_id=c.creator_id)).language

    await chat.write("Hola")
    await chat.answer(PreparedReply(text="Hola! Quin menjar?"))
    assert await language() is None  # nothing saved yet

    await chat.write("Un grec")
    await chat.answer(save(main_cuisine="Greek", language="ca"), PreparedReply(text="Bé"))
    assert await language() == "ca"

    # A save that fails changes nothing.
    await chat.write("Martian food")
    wrong = save(main_cuisine="Martian", language="en")
    await chat.answer(wrong, PreparedReply(text="Hmm"))
    assert await language() == "ca"

    await chat.write("Let's make it Italian")
    await chat.answer(save(main_cuisine="Italian", language="en"), PreparedReply(text="Ok"))
    assert await language() == "en"
    assert (await chat.brand()).main_cuisine is not None


REFUSED = PreparedReply(text="I", stop_reason=StopReason.REFUSED)


async def test_a_refused_message_does_not_block_the_conversation(chat: Chat) -> None:
    await chat.write("Un grec")
    await chat.answer(PreparedReply(text="Bona idea"))
    answered = chat.fake.requests[-1].history

    await chat.write("something refused")
    await chat.answer(REFUSED)
    await chat.write("A Vic")
    assert (await chat.answer(PreparedReply(text="Fet")))[-1] == TurnDone()
    sent = chat.fake.requests[-1].history
    assert sent[: len(answered)] == answered
    assert sent[-1] == CreatorMessage("A Vic")
    assert CreatorMessage("something refused") not in sent
    # It is still stored, so the creator and HQ can read it.
    assert CreatorMessage("something refused") in await chat.history()


async def test_a_refusal_after_the_action_keeps_the_concept(chat: Chat) -> None:
    await chat.write("Un grec")
    await chat.answer(save(**GREEK), REFUSED)
    assert (await chat.brand()).is_fusion
    await chat.write("A Vic")
    await chat.answer(PreparedReply(text="Fet"))
    # Its action goes too: an action without its message would be rejected.
    message, note = chat.fake.requests[-1].history
    assert message == CreatorMessage("A Vic")
    assert isinstance(note, SystemNote)
    assert "Greek" in note.text  # but the assistant knows what was saved


async def test_a_refused_message_cannot_be_retried_even_after_a_failure(
    chat: Chat, open_context: OpenContext
) -> None:
    await chat.write("Un grec")
    await chat.answer(LlmError("Busy"))
    await chat.write("something refused")
    await chat.answer(REFUSED)
    c = chat.conversation
    async with open_context() as ctx:
        opened = await open_conversation(ctx, c.id, creator_id=c.creator_id)
        assert opened.is_unanswered is False
        # A retry would answer the first message as if it were the refused one.
        with pytest.raises(ConflictError):
            await prepare_retry(ctx, c.id, creator_id=c.creator_id)
    # The first message is still answered together with the next one.
    await chat.write("A Vic")
    await chat.answer(PreparedReply(text="Fet"))
    sent = chat.fake.requests[-1].history
    assert sent[:2] == (CreatorMessage("Un grec"), CreatorMessage("A Vic"))


async def test_an_unanswered_message_cannot_block_the_conversation(chat: Chat) -> None:
    """The first message is what the filters refuse, but its own reply failed before that."""
    await chat.write("Un grec")
    await chat.answer(PreparedReply(text="Bona idea"))
    answered = chat.fake.requests[-1].history
    await chat.write("something refused")
    await chat.answer(LlmError("Busy"))
    for text in ("Hola?", "Hi ets?"):  # refused only because of the message before
        await chat.write(text)
        await chat.answer(REFUSED)
    await chat.write("A Vic")
    assert (await chat.answer(PreparedReply(text="Fet")))[-1] == TurnDone()
    sent = chat.fake.requests[-1].history
    assert CreatorMessage("something refused") not in sent
    assert sent[: len(answered)] == answered
    assert CreatorMessage("A Vic") in sent


async def test_a_reply_is_not_a_failure_if_only_its_record_fails(
    chat: Chat, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def crash(*_: Any, **__: Any) -> None:
        raise RuntimeError("secret words of the creator")

    await chat.write("grec")
    monkeypatch.setattr(ConversationRepository, "add_run", crash)
    with capture_logs() as logs:
        events = await chat.answer(PreparedReply(text="Fet"))
    assert events == [TextPiece("Fet"), TurnDone()]
    assert (logs[-1]["event"], logs[-1]["error"]) == ("run_not_recorded", "RuntimeError")
    assert "secret" not in repr(logs)
    assert (await chat.history())[-1] == AgentReply(({"type": "text", "text": "Fet"},), text="Fet")


def test_the_settings_choose_the_instructions(settings: Settings) -> None:
    chosen = settings.model_copy(update={"agent_instructions": "brand_builder_v1"})
    for given, version in ((settings, CURRENT_VERSION), (chosen, "brand_builder_v1")):
        assert create_app(given).state.turns._agent.instructions.version == version
