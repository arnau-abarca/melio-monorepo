"""Conversations, their messages and the record of each AI run (task 2.9)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from melio.modules.ai.ports import HistoryItem, TokenUsage


class Language(StrEnum):
    SPANISH = "es"
    CATALAN = "ca"
    ENGLISH = "en"


@dataclass(slots=True, kw_only=True)
class Conversation:
    id: UUID
    creator_id: UUID
    brand_id: UUID  # each conversation has its own brand (FR-7)
    # Copied from the creator, so the success metric can leave out internal tests (C4).
    is_internal_test: bool
    language: Language | None = None  # unknown until the agent first saves the concept (C6)
    # When the creator sent their first message, which is when the metric starts counting.
    started_at: datetime | None = None
    created_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredMessage:
    position: int  # 1, 2, 3... within the conversation
    item: HistoryItem
    created_at: datetime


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
