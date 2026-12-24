"""The agent's turn, with prepared replies (task 2.14)."""

import json
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from structlog.testing import capture_logs

from melio.infra.context import Context, OpenContext, context_opener
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.kernel.cities import City
from melio.kernel.errors import NotFoundError, ValidationFailedError
from melio.modules import brands
from melio.modules.ai import (
    ActionResults,
    AgentReply,
    CreatorMessage,
    HistoryItem,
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
)
from melio.modules.ai.application.agent_context import build_request
from melio.modules.ai.application.conversations import start_conversation
from melio.modules.ai.domain.conversation import AiRun, Conversation, RunResult
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.application.profile import accept_privacy_notice
from melio.modules.partners.domain.creator import SocialAccount, SocialPlatform

GREEK = {"main_cuisine": "Greek", "secondary_cuisine": "Mexican", "city": "Vic"}


def save(**concept: Any) -> PreparedReply:
    return PreparedReply(
        actions=(("save_restaurant_concept", concept),),
        usage=TokenUsage(input_tokens=100, cache_write_tokens=10, output_tokens=20),
    )


@pytest.fixture
def open_context(app: FastAPI) -> OpenContext:
    return context_opener(app.state)


@pytest.fixture
async def conversation(open_context: OpenContext) -> Conversation:
    async with open_context() as ctx:
        account = SocialAccount(SocialPlatform.TIKTOK, "ana")
        new = NewCreator(email="a@example.com", social_account=account, city=City.from_text("BCN"))
        ana = await create_creator(ctx, new, hq_user="marta")
        await accept_privacy_notice(ctx, ana.id, version="v1")
        return (await start_conversation(ctx, ana.id)).conversation


class Chat:
    def __init__(self, open_context: OpenContext, conversation: Conversation) -> None:
        self.open_context = open_context
        self.conversation = conversation
        self.fake = FakeLlmProvider()
        self.agent = Agent(open_context=open_context, provider=self.fake)

    async def write(self, text: str) -> None:
        async with self.open_context() as ctx:
            await add_creator_message(
                ctx, self.conversation.id, text, creator_id=self.conversation.creator_id
            )

    async def answer(self, *replies: PreparedReply | LlmError) -> list[TurnEvent]:
        self.fake.prepare(*replies)
        turn = self.agent.answer(self.conversation.id, creator_id=self.conversation.creator_id)
        return [event async for event in turn]

    async def history(self) -> list[HistoryItem]:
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
def chat(open_context: OpenContext, conversation: Conversation) -> Chat:
    return Chat(open_context, conversation)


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
    assert (run.model, run.instructions_version) == ("claude-opus-5-5", "brand_builder_v1")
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
    assert await chat.history() == before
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
