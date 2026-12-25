"""Database tables of the brands module (task 2.3)."""

from uuid import UUID

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from melio.infra.database import Base, RecordMixin


class BrandRecord(RecordMixin, Base):
    __tablename__ = "brands_brands"

    # Belongs to the partners module, so it is not a database link.
    creator_id: Mapped[UUID] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    main_cuisine: Mapped[str | None] = mapped_column(String(50), index=True)
    main_cuisine_description: Mapped[str | None] = mapped_column(String(100))
    secondary_cuisine: Mapped[str | None] = mapped_column(String(50), index=True)
    secondary_cuisine_description: Mapped[str | None] = mapped_column(String(100))
    food_format: Mapped[str | None] = mapped_column(String(50), index=True)
    food_format_description: Mapped[str | None] = mapped_column(String(100))
    summary: Mapped[str | None] = mapped_column(String(300))
    original_words: Mapped[list[str]] = mapped_column(JSON)
    city_as_written: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    city_from_profile: Mapped[bool]
    # Worked out from the city, and saved only so that HQ can filter by it.
    market: Mapped[str | None] = mapped_column(String(20), index=True)
