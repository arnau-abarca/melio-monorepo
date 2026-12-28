"""Database tables of the ai module (tasks 2.9 and 5.4)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from melio.infra.database import Base, RecordMixin, UtcDateTime


class ConversationRecord(RecordMixin, Base):
    __tablename__ = "ai_conversations"

    # These belong to other modules, so they are not database links.
    creator_id: Mapped[UUID] = mapped_column(index=True)
    brand_id: Mapped[UUID] = mapped_column(unique=True)
    is_internal_test: Mapped[bool]
    language: Mapped[str | None] = mapped_column(String(2))
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, index=True)


class MessageRecord(RecordMixin, Base):
    __tablename__ = "ai_messages"
    __table_args__ = (UniqueConstraint("conversation_id", "position"),)

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    author: Mapped[str] = mapped_column(String(20))
    # Plain JSON, which keeps the content exactly as received (PostgreSQL's JSONB would not).
    content: Mapped[Any] = mapped_column(JSON)


class RunRecord(RecordMixin, Base):
    __tablename__ = "ai_runs"

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True
    )
    model: Mapped[str] = mapped_column(String(100))
    instructions_version: Mapped[str] = mapped_column(String(50))
    actions: Mapped[list[str]] = mapped_column(JSON)
    input_tokens: Mapped[int]
    cache_write_tokens: Mapped[int]
    cache_read_tokens: Mapped[int]
    output_tokens: Mapped[int]
    cost_micro_usd: Mapped[int]
    duration_ms: Mapped[int]
    result: Mapped[str] = mapped_column(String(20))


class ImageJobRecord(RecordMixin, Base):
    __tablename__ = "ai_image_jobs"

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True
    )
    # The brand, the dish and the file belong to other modules, so they are not database links.
    brand_id: Mapped[UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(20))
    dish_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(20), index=True)
    attempts: Mapped[int]
    cost_micro_usd: Mapped[int]
    file_id: Mapped[UUID | None]
    error: Mapped[str | None] = mapped_column(String(50))
