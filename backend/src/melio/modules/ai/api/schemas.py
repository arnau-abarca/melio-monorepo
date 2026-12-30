"""Shapes of the responses about conversations and images."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.schemas import RequestModel
from melio.kernel.languages import Language
from melio.modules import brands
from melio.modules.ai.agent import MAX_MESSAGE_LENGTH
from melio.modules.ai.application.conversations import ConversationWithBrand, VisibleMessage
from melio.modules.ai.application.images import BrandImage
from melio.modules.ai.domain.images import ImageKind, ImageProgress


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
    items: list[ConversationOut] = Field(description="Newest first")


class MessageOut(BaseModel):
    author: Literal["creator", "agent"] = Field(description="`agent` is the assistant")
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


class ImageOut(BaseModel):
    id: UUID
    kind: ImageKind = Field(description="`main` is the main image of the brand")
    logo_number: int | None = Field(
        description="Only for a logo made by Melio: how to refer to it in the conversation"
    )
    dish_id: UUID | None = Field(description="Only for the image of a dish")
    status: ImageProgress = Field(description="`pending` until it is ready or has failed")
    file_id: UUID | None = Field(description="Once it is ready")
    download_link: str | None = Field(description="Once it is ready")
    error: str | None = Field(
        description="Only if it failed: the code of the reason, such as `image_refused` or "
        "`image_unavailable`"
    )

    @classmethod
    def from_domain(cls, image: BrandImage, *, files_url: str = "/v1/studio/files") -> Self:
        job = image.job
        return cls(
            id=job.id,
            kind=job.kind,
            logo_number=image.logo_number,
            dish_id=job.dish_id,
            status=job.progress,
            file_id=job.file_id,
            download_link=f"{files_url}/{job.file_id}" if job.file_id else None,
            error=job.error,
        )
