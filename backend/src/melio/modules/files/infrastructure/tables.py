"""Database tables of the files module (tasks 4.2 and 7.2)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from melio.infra.database import Base, RecordMixin, UtcDateTime


class FileRecord(RecordMixin, Base):
    """Only the record. The contents are in the file storage."""

    __tablename__ = "files_files"

    # These belong to other modules, so they are not database links.
    creator_id: Mapped[UUID] = mapped_column(index=True)
    conversation_id: Mapped[UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(150))
    type: Mapped[str] = mapped_column(String(10))
    size: Mapped[int]
    location: Mapped[str] = mapped_column(String(200))
    copy_location: Mapped[str | None] = mapped_column(String(200))
    # One of the two is always empty: how the agent reads it, or why it cannot.
    read_as: Mapped[str | None] = mapped_column(String(10))
    problem: Mapped[str | None] = mapped_column(String(20))
    text: Mapped[str | None] = mapped_column(Text)
    text_is_cut: Mapped[bool]
    is_generated: Mapped[bool]
    rights_confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class PendingRemovalRecord(RecordMixin, Base):
    """Contents that nobody has a record of any more. It does not say whose they were, and it goes
    once they are removed."""

    __tablename__ = "files_pending_removals"

    location: Mapped[str] = mapped_column(String(200), unique=True)
    next_try_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
