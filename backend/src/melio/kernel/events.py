"""Domain events (task 1.14): dated facts about what happened, and who did it."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class ActorType(StrEnum):
    CREATOR = "creator"
    AGENT = "agent"
    HQ = "hq"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True, kw_only=True)
class DomainEvent:
    """`type` is in the past tense, such as `CreatorCreated`.

    `creator_id` is the creator the event is about, so their events can be deleted with
    the rest of their data. Never put contact details in `details`.
    """

    type: str
    record_type: str
    record_id: UUID
    creator_id: UUID | None
    actor_type: ActorType
    actor_id: str | None = None
    occurred_at: datetime
    details: Mapping[str, Any] = field(default_factory=dict)
