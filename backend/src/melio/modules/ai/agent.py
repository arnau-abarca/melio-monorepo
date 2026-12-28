"""The agent's turn (task 2.14): from the creator's message to the complete reply.

Each step is saved in its own short transaction, and none is open while Claude writes. A
reply and the results of its actions are saved together, so the stored history is always one
that the model accepts, whatever fails.
"""

import time
import traceback
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from uuid import UUID

import structlog

from melio.infra.agent_actions import ActionScope, CreatorWords
from melio.infra.context import Context, OpenContext
from melio.kernel.errors import ConflictError, ValidationFailedError
from melio.kernel.events import ActorType, DomainEvent
from melio.kernel.languages import Language
from melio.modules import brands, files, partners
from melio.modules.ai.application.actions import ActionRegistry, brand_builder_actions
from melio.modules.ai.application.agent_context import (
    attached_files,
    build_request,
    note_if_changed,
)
from melio.modules.ai.application.image_action import REQUEST_IMAGE
from melio.modules.ai.application.images import generated_logos
from melio.modules.ai.domain.conversation import (
    AiRun,
    CompleteMark,
    Conversation,
    RefusalMark,
    RunResult,
    StoredItem,
    is_unanswered,
    usable_history,
)
from melio.modules.ai.domain.pricing import cost_in_micro_usd
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.ports import (
    ActionCall,
    ActionResults,
    AgentReply,
    CreatorMessage,
    HistoryItem,
    LlmError,
    LlmFileError,
    LlmProvider,
    StopReason,
    TextPiece,
    TokenUsage,
    TurnResult,
)
from melio.modules.ai.prompts import Instructions, load_instructions

logger = structlog.get_logger("melio.agent")

# Calls to the model in one turn. Normally two: one to save the concept and one to reply. The
# most is for a new brand with a recipe for each dish, if the agent saves them one by one.
MAX_STEPS = 12
MAX_MESSAGE_LENGTH = 20_000


@dataclass(frozen=True, slots=True)
class ConceptSaved:
    brand: brands.Brand


@dataclass(frozen=True, slots=True)
class TurnDone:
    pass


@dataclass(frozen=True, slots=True)
class TurnFailed:
    """The creator's message is kept, and so is any concept already saved."""

    code: str
    message: str
    can_retry: bool = True  # not if the same message would fail again


type TurnEvent = TextPiece | ConceptSaved | TurnDone | TurnFailed


async def add_creator_message(
    ctx: Context, conversation_id: UUID, text: str, *, creator_id: UUID
) -> None:
    """Saves the message exactly as written, with what we know now if that has changed.

    The files attached since the last message go with it.

    The first message is what starts the conversation for the success metric (spec, section 9).
    """
    if not text.strip():
        raise ValidationFailedError(
            "The message is empty", code="message_empty", details={"field": "text"}
        )
    if len(text) > MAX_MESSAGE_LENGTH:
        raise ValidationFailedError(
            "The message is too long",
            code="message_too_long",
            details={"field": "text", "max_length": MAX_MESSAGE_LENGTH},
        )
    repository = ConversationRepository(ctx.session)
    conversation = await repository.get(conversation_id, creator_id=creator_id)
    messages = await repository.messages(conversation_id)
    note = await note_if_changed(ctx, conversation, usable_history(messages))
    # Of every message, also refused ones: the agent does not get the same file twice.
    sent = {
        file_id
        for message in messages
        if isinstance(message.item, CreatorMessage)
        for file_id in message.item.files
    }
    attached = await files.list_files(ctx, conversation_id, creator_id=creator_id)
    new: list[HistoryItem] = [
        CreatorMessage(text, tuple(file.id for file in attached if file.id not in sent))
    ]
    if note is not None:
        new.append(note)
    now = ctx.clock.now()
    await repository.add_messages(conversation_id, new, now)
    await partners.record_creator_activity(ctx, creator_id)
    if conversation.started_at is None:
        conversation.started_at = now
        await repository.save(conversation)
        await ctx.publish(
            DomainEvent(
                type="ConversationStarted",
                record_type="conversation",
                record_id=conversation_id,
                creator_id=creator_id,
                actor_type=ActorType.CREATOR,
                actor_id=str(creator_id),
                occurred_at=now,
                details={
                    "brand_id": str(conversation.brand_id),
                    "is_internal_test": conversation.is_internal_test,
                },
            )
        )


async def prepare_retry(ctx: Context, conversation_id: UUID, *, creator_id: UUID) -> None:
    """Checks that there is a message to answer again (C7). Nothing is added."""
    repository = ConversationRepository(ctx.session)
    await repository.get(conversation_id, creator_id=creator_id)
    if not is_unanswered(await repository.messages(conversation_id)):
        raise ConflictError("There is no unanswered message to retry", code="nothing_to_retry")
    await partners.record_creator_activity(ctx, creator_id)


@dataclass(slots=True)
class _Tally:
    """What the turn has used so far."""

    usage: TokenUsage = field(default_factory=TokenUsage)
    actions: list[str] = field(default_factory=list)
    result: RunResult = RunResult.FAILED


class _TurnStoppedError(Exception):
    def __init__(self, result: RunResult, code: str, message: str) -> None:
        super().__init__(code)
        self.result = result
        self.failure = TurnFailed(code, message, can_retry=result is not RunResult.REFUSED)


_STOPPED = {
    StopReason.REFUSED: (
        RunResult.REFUSED,
        "ai_refused",
        "The assistant cannot answer this message. Please write it in another way",
    ),
    StopReason.TOO_LONG: (
        RunResult.TOO_LONG, "ai_reply_too_long", "The reply was too long. Please try again",
    ),
}  # fmt: skip
_REFUSED_WITH_FILES = (
    RunResult.REFUSED,
    "ai_refused",
    "The assistant cannot answer this message. Please write it in another way and attach its "
    "files again",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Agent:
    open_context: OpenContext
    provider: LlmProvider
    storage: files.FileStorage
    actions: ActionRegistry = brand_builder_actions
    instructions: Instructions = field(default_factory=load_instructions)

    async def answer(self, conversation_id: UUID, *, creator_id: UUID) -> AsyncIterator[TurnEvent]:
        """Answers what is pending. The last event is always `TurnDone` or `TurnFailed`.

        The run is recorded in every case, because a failed turn can cost money too.
        """
        started = time.perf_counter()
        tally = _Tally()
        ending: TurnDone | TurnFailed = TurnDone()
        try:
            async for event in self._steps(conversation_id, creator_id, tally):
                yield event
            tally.result = RunResult.COMPLETED
        except LlmFileError as error:
            # Left out from now on, like a refused message. Otherwise the file would make every
            # later message fail too.
            await self._save(conversation_id, [RefusalMark()])
            ending = TurnFailed(error.code, error.message, can_retry=False)
        except LlmError as error:
            ending = TurnFailed(error.code, error.message)
        except _TurnStoppedError as stopped:
            tally.result, ending = stopped.result, stopped.failure
        except Exception as error:
            # Where it failed but not the message, which could repeat what the creator wrote.
            where = [f"{f.name}:{f.lineno}" for f in traceback.extract_tb(error.__traceback__)]
            logger.error("turn_failed", error=type(error).__name__, where=where[-5:])
            ending = TurnFailed("internal_error", "Something went wrong on our side")
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000)
            await self._record_run(conversation_id, tally, duration_ms)
        yield ending

    async def _steps(
        self, conversation_id: UUID, creator_id: UUID, tally: _Tally
    ) -> AsyncIterator[TextPiece | ConceptSaved]:
        async with self.open_context() as ctx:
            repository = ConversationRepository(ctx.session)
            conversation = await repository.get(conversation_id, creator_id=creator_id)
            messages = await repository.messages(conversation_id)
            history = usable_history(messages)
            found = await files.list_files(ctx, conversation_id, creator_id=creator_id)
            logos = await generated_logos(ctx, conversation.brand_id)
        attached = await attached_files(self.storage, found) if _has_files(history) else {}
        scope = ActionScope(
            creator_id=creator_id,
            brand_id=conversation.brand_id,
            conversation_id=conversation_id,
            messages=tuple(
                CreatorWords(message.id, message.item.text)
                for message in messages
                if isinstance(message.item, CreatorMessage)
            ),
            creator_words=_words_to_answer(history),
            generated_logos=logos,
        )

        any_text = False
        written, new_dishes = "", list[str]()
        for _ in range(MAX_STEPS):
            result: TurnResult | None = None
            first_piece = True
            request = build_request(self.instructions, self.actions, history, attached)
            async for item in self.provider.stream_turn(request):
                if isinstance(item, TurnResult):
                    result = item
                    continue
                if first_piece and any_text:
                    yield TextPiece("\n\n")  # it also wrote something before the action
                first_piece, any_text = False, True
                written += item.text
                yield item
            if result is None:
                raise LlmError("The AI assistant is not available right now. Please try again")
            tally.usage += result.usage

            if result.stop_reason is StopReason.ACTIONS and result.action_calls:
                results, brand = await self._run_actions(conversation, scope, result, tally)
                history += [result.reply, results]
                new_dishes += _dishes_added(result.action_calls)
                if brand is not None:
                    yield ConceptSaved(brand)
            elif result.stop_reason is StopReason.DONE and result.reply.text.strip():
                await self._save(conversation_id, [result.reply])
                return
            elif (
                result.stop_reason is StopReason.DONE
                and _has_readable_reply(history)
                and not _is_menu_unseen(new_dishes, written)
            ):
                # It said everything before the action and has nothing to add. The empty reply
                # is not stored, because the model would reject it.
                await self._save(conversation_id, [CompleteMark()])
                return
            else:
                # Not stored: the model rejects a history with a cut-off or empty reply.
                if result.stop_reason is StopReason.REFUSED:
                    await self._save(conversation_id, [RefusalMark()])
                    if _has_files(_newest_message(history)):
                        # They are left out together with the message.
                        raise _TurnStoppedError(*_REFUSED_WITH_FILES)
                if result.stop_reason in _STOPPED:
                    raise _TurnStoppedError(*_STOPPED[result.stop_reason])
                raise LlmError("The AI assistant did not reply. Please try again")
        raise _TurnStoppedError(
            RunResult.TOO_MANY_STEPS,
            "ai_too_many_steps",
            "The assistant could not finish its reply. Please try again",
        )

    async def _run_actions(
        self, conversation: Conversation, scope: ActionScope, result: TurnResult, tally: _Tally
    ) -> tuple[ActionResults, brands.Brand | None]:
        """Also returns the brand if any action changed it."""
        async with self.open_context() as ctx:
            results = ActionResults(
                tuple([await self.actions.run(ctx, scope, call) for call in result.action_calls])
            )
            await ConversationRepository(ctx.session).add_messages(
                conversation.id, [result.reply, results], ctx.clock.now()
            )
            brand = None
            done = [
                call
                for call, outcome in zip(result.action_calls, results.results, strict=True)
                if not outcome.is_error
            ]
            await self._save_language(ctx, conversation, done)
            if any(call.name != REQUEST_IMAGE.name for call in done):
                brand = await brands.get_brand(ctx, scope.brand_id, creator_id=scope.creator_id)
        tally.actions += [call.name for call in result.action_calls]
        return results, brand

    async def _save_language(
        self, ctx: Context, conversation: Conversation, done: Sequence[ActionCall]
    ) -> None:
        """The language of the latest concept save, so a change of language is noticed (C6)."""
        # Already checked by the action, or it would not have been done.
        reported = [Language(call.input["language"]) for call in done if "language" in call.input]
        if reported and reported[-1] is not conversation.language:
            conversation.language = reported[-1]
            await ConversationRepository(ctx.session).save(conversation)

    async def _save(self, conversation_id: UUID, items: Sequence[StoredItem]) -> None:
        async with self.open_context() as ctx:
            await ConversationRepository(ctx.session).add_messages(
                conversation_id, items, ctx.clock.now()
            )

    async def _record_run(self, conversation_id: UUID, tally: _Tally, duration_ms: int) -> None:
        """If it fails, the turn still ends as it did: the creator may already have the reply."""
        try:
            await self._add_run(conversation_id, tally, duration_ms)
        except Exception as error:
            logger.error("run_not_recorded", error=type(error).__name__, usage=asdict(tally.usage))

    async def _add_run(self, conversation_id: UUID, tally: _Tally, duration_ms: int) -> None:
        async with self.open_context() as ctx:
            await ConversationRepository(ctx.session).add_run(
                AiRun(
                    id=ctx.ids.new_id(),
                    conversation_id=conversation_id,
                    model=self.provider.model,
                    instructions_version=self.instructions.version,
                    actions=tuple(tally.actions),
                    usage=tally.usage,
                    cost_micro_usd=cost_in_micro_usd(self.provider.model, tally.usage),
                    duration_ms=duration_ms,
                    result=tally.result,
                    created_at=ctx.clock.now(),
                )
            )


def _has_files(history: Sequence[HistoryItem]) -> bool:
    return any(isinstance(item, CreatorMessage) and item.files for item in history)


def _newest_message(history: Sequence[HistoryItem]) -> Sequence[HistoryItem]:
    return [item for item in history if isinstance(item, CreatorMessage)][-1:]


def _has_readable_reply(history: Sequence[HistoryItem]) -> bool:
    """Whether the creator can already read something in answer to their last message."""
    for item in reversed(history):
        if isinstance(item, CreatorMessage):
            return False
        if isinstance(item, AgentReply) and item.text.strip():
            return True
    return False


def _dishes_added(calls: Sequence[ActionCall]) -> list[str]:
    """The names of the dishes that the agent sent, whether or not they could be saved."""
    names: list[str] = []
    for call in calls:
        dishes = call.input.get("add_dishes") if call.name == "save_brand_draft" else None
        if isinstance(dishes, list):
            names += [str(d["name"]) for d in dishes if isinstance(d, Mapping) and "name" in d]
    return names


def _is_menu_unseen(new_dishes: Sequence[str], written: str) -> bool:
    """Whether the agent prepared a whole menu and never showed it.

    Before a full proposal it says that it is going to prepare the brand. That sentence alone
    is not a reply: without this check, the creator would wait for a brand that never comes.
    """
    text = written.casefold()
    return len(new_dishes) >= brands.MIN_DISHES and not any(
        name.casefold() in text for name in new_dishes
    )


def _words_to_answer(history: Sequence[HistoryItem]) -> str:
    """Everything the creator wrote since the last reply they could read.

    Usually one message, but more if an earlier reply failed.
    """
    words: list[str] = []
    for item in reversed(history):
        if isinstance(item, CreatorMessage):
            words.append(item.text)
        elif isinstance(item, AgentReply) and item.text.strip() and words:
            break
    return "\n\n".join(reversed(words))
