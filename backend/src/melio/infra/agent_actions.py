"""How a module offers one of its use cases to the AI agent (task 2.11).

The type is shared because `brands` offers actions and `ai` runs them, and `brands` cannot
depend on `ai`.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from melio.infra.context import Context


class ApprovalLevel(StrEnum):
    AUTO = "auto"  # the agent may do it by itself
    REQUIRES_APPROVAL = "requires_approval"  # only a person may do it


@dataclass(frozen=True, slots=True)
class CreatorWords:
    """One message, exactly as the creator wrote it."""

    message_id: UUID
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ActionScope:
    """What an action works on. Our code sets it from the conversation, never the model."""

    creator_id: UUID
    brand_id: UUID
    conversation_id: UUID
    messages: tuple[CreatorWords, ...]  # all of the creator's, oldest first
    creator_words: str  # the message being answered, exactly as the creator wrote it
    # The files of the logos made for the brand, in order: the first is logo 1. None: not ready
    # or failed. The numbers never change.
    generated_logos: tuple[UUID | None, ...] = ()


class ActionInput(BaseModel):
    """What the model fills in. Anything we did not ask for, such as an ID, is refused."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentAction[I: ActionInput]:
    name: str
    description: str  # the model reads it
    input_type: type[I]
    approval: ApprovalLevel
    # Returns what the model is told afterwards.
    run: Callable[[Context, ActionScope, I], Awaitable[Mapping[str, Any]]]
