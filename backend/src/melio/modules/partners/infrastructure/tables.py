"""Database tables of the partners module (task 1.19)."""

from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from melio.infra.database import Base, RecordMixin, UtcDateTime


class CreatorRecord(RecordMixin, Base):
    __tablename__ = "partners_creators"

    email: Mapped[str] = mapped_column(String(254), unique=True)
    social_platform: Mapped[str] = mapped_column(String(20))
    social_handle: Mapped[str] = mapped_column(String(100))
    name: Mapped[str | None] = mapped_column(String(100))
    city_as_written: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    follower_range: Mapped[str | None] = mapped_column(String(20))
    # Not asked: both empty. Not sure: true and no city.
    audience_not_sure: Mapped[bool | None]
    audience_city_as_written: Mapped[str | None] = mapped_column(String(100))
    audience_city: Mapped[str | None] = mapped_column(String(100))
    privacy_notice_version: Mapped[str | None] = mapped_column(String(50))
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    is_internal_tester: Mapped[bool]
    last_activity_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
