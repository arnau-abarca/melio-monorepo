"""Conversations, their messages and the record of each AI run (task 2.9)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from melio.kernel.languages import Language
from melio.modules.ai.ports import (
    ActionResults,
    AgentReply,
    CreatorMessage,
    HistoryItem,
    SystemNote,
    TokenUsage,
)


@dataclass(slots=True, kw_only=True)
class Conversation:
    id: UUID
    creator_id: UUID
    brand_id: UUID  # each conversation has its own brand (FR-7)
    # Copied from the creator, so the success metric can leave out internal tests (C4).
    is_internal_test: bool
    language: Language | None = None  # reported with each concept save (C6)
    # When the creator sent their first message, which is when the metric starts counting.
    started_at: datetime | None = None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RefusalMark:
    """The provider refused the creator's message before this mark, because of its safety filters
    or because it could not open an attached file."""


@dataclass(frozen=True, slots=True)
class CompleteMark:
    """The turn ended well, although the last thing stored is the results of its actions.

    The model said everything before the action and added nothing after it (task 3.18).
    """


type StoredItem = HistoryItem | RefusalMark | CompleteMark


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredMessage:
    id: UUID
    position: int  # 1, 2, 3... within the conversation
    item: StoredItem
    created_at: datetime


def usable_history(messages: Iterable[StoredMessage]) -> list[HistoryItem]:
    """What the model may see. A refused message, and all that followed it, is left out.

    Otherwise it would be refused again with every later message, and the conversation would
    be stuck. People can still read it. No reply came after it, so nothing the model has
    written depends on it.

    The cause can also be an earlier message that is still waiting because its reply failed. So
    a second refusal without a reply in between leaves out everything that is waiting.
    """
    usable: list[HistoryItem] = []
    waiting_from = 0  # where the messages without a complete reply begin
    complete_until = 0  # what comes before is answered, even if it ends with action results
    refused_before = False
    for message in messages:
        item = message.item
        if isinstance(item, RefusalMark):
            newest = max(i for i, old in enumerate(usable) if isinstance(old, CreatorMessage))
            del usable[waiting_from if refused_before else newest :]
            refused_before = True
            continue
        if isinstance(item, CompleteMark):
            complete_until = len(usable)
            continue
        if isinstance(item, CreatorMessage) and (
            len(usable) == complete_until or isinstance(usable[-1], AgentReply)
        ):
            waiting_from, refused_before = len(usable), False
        usable.append(item)
    return usable


def is_unanswered(messages: Sequence[StoredMessage]) -> bool:
    """Whether answering again makes sense. Not after a complete reply, nor after a refusal,
    even if an earlier message is also waiting: the creator writes again, and both are then
    answered together.
    """
    if messages and isinstance(messages[-1].item, RefusalMark | CompleteMark):
        return False
    history = usable_history(messages)
    last = next((item for item in reversed(history) if not isinstance(item, SystemNote)), None)
    # Action results come last when the turn failed after saving the concept.
    return isinstance(last, CreatorMessage | ActionResults)


class RunResult(StrEnum):
    COMPLETED = "completed"
    TOO_LONG = "too_long"  # cut off at the length limit
    TOO_MANY_STEPS = "too_many_steps"  # kept asking for actions
    REFUSED = "refused"  # by the provider's safety filters
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class AiRun:
    """One agent turn: everything done to answer one message, perhaps in several calls."""

    id: UUID
    conversation_id: UUID
    model: str
    instructions_version: str
    actions: tuple[str, ...]  # names of the actions used, in order
    usage: TokenUsage
    cost_micro_usd: int
    duration_ms: int
    result: RunResult
    created_at: datetime
