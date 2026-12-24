"""Shapes of the responses about conversations."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.schemas import RequestModel
from melio.kernel.languages import Language
from melio.modules import brands
from melio.modules.ai.agent import MAX_MESSAGE_LENGTH
from melio.modules.ai.application.conversations import ConversationWithBrand, VisibleMessage


class MessageIn(RequestModel):
    text: str = Field(
        max_length=MAX_MESSAGE_LENGTH, examples=["Un restaurante griego-mexicano con humor"]
    )


class ConversationOut(BaseModel):
    id: UUID
    language: Language | None = Field(description="Empty until the concept is first saved")
    started_at: datetime | None = Field(description="Empty until the first message")
    created_at: datetime
    brand: brands.BrandOut

    @classmethod
    def from_domain(cls, found: ConversationWithBrand) -> Self:
        return cls(
            id=found.conversation.id,
            language=found.conversation.language,
            started_at=found.conversation.started_at,
            created_at=found.conversation.created_at,
            brand=brands.BrandOut.from_domain(found.brand),
        )


class ConversationListOut(BaseModel):
    items: list[ConversationOut]


class MessageOut(BaseModel):
    author: Literal["creator", "agent"]
    text: str
    created_at: datetime

    @classmethod
    def from_domain(cls, message: VisibleMessage) -> Self:
        author: Literal["creator", "agent"] = "creator" if message.from_creator else "agent"
        return cls(author=author, text=message.text, created_at=message.created_at)


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = Field(description="Oldest first")
    is_replying: bool = Field(description="A reply is being written: ask again in a moment")
    can_retry: bool = Field(description="The last message has no reply because it failed")
