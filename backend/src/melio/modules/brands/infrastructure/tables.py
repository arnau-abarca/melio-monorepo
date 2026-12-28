"""Database tables of the brands module (tasks 2.3, 3.6 and 3.7)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from melio.infra.database import Base, RecordMixin, UtcDateTime

# Unknown is an empty cell, not the JSON word "null".
_OPTIONAL_JSON = JSON(none_as_null=True)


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

    name: Mapped[str | None] = mapped_column(String(100))
    story: Mapped[str | None] = mapped_column(String(2000))
    tone_of_voice: Mapped[str | None] = mapped_column(String(500))
    colors: Mapped[list[dict[str, Any]] | None] = mapped_column(_OPTIONAL_JSON)
    typography: Mapped[str | None] = mapped_column(String(500))
    logo_idea: Mapped[str | None] = mapped_column(String(1000))
    packaging_idea: Mapped[str | None] = mapped_column(String(1000))
    target_customer: Mapped[str | None] = mapped_column(String(1000))
    positioning: Mapped[str | None] = mapped_column(String(1000))
    value_proposition: Mapped[str | None] = mapped_column(String(1000))
    equipment: Mapped[list[dict[str, Any]] | None] = mapped_column(_OPTIONAL_JSON)
    techniques: Mapped[list[str] | None] = mapped_column(_OPTIONAL_JSON)
    complexity: Mapped[str | None] = mapped_column(String(10), index=True)
    complexity_reason: Mapped[str | None] = mapped_column(String(500))
    # Which of the columns above the agent estimated.
    estimated_fields: Mapped[list[str]] = mapped_column(JSON)
    # Not asked: all three empty. Not sure: true and no amount.
    desired_earnings_not_sure: Mapped[bool | None]
    desired_earnings_minor: Mapped[int | None]
    desired_earnings_currency: Mapped[str | None] = mapped_column(String(3))
    # Belongs to the files module, so it is not a database link.
    logo_file_id: Mapped[UUID | None]
    concept_accepted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    dishes: Mapped[list[DishRecord]] = relationship(
        order_by="DishRecord.position", cascade="all, delete-orphan", passive_deletes=True
    )
    recipes: Mapped[list[RecipeRecord]] = relationship(
        order_by="RecipeRecord.position", cascade="all, delete-orphan", passive_deletes=True
    )


class DishRecord(RecordMixin, Base):
    __tablename__ = "brands_dishes"

    brand_id: Mapped[UUID] = mapped_column(
        ForeignKey("brands_brands.id", ondelete="CASCADE"), index=True
    )
    # Not unique in the database: when a dish is removed, the others move up one by one.
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))
    main_ingredients: Mapped[list[str] | None] = mapped_column(_OPTIONAL_JSON)
    price_minor: Mapped[int | None]
    price_currency: Mapped[str | None] = mapped_column(String(3))
    # Which of the columns above the agent estimated.
    estimated_fields: Mapped[list[str]] = mapped_column(JSON)
    # Only if this dish has its own amount. Otherwise the one for the menu applies.
    own_earnings_minor: Mapped[int | None]
    own_earnings_currency: Mapped[str | None] = mapped_column(String(3))


class RecipeRecord(RecordMixin, Base):
    __tablename__ = "brands_recipes"

    brand_id: Mapped[UUID] = mapped_column(
        ForeignKey("brands_brands.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(100))
    original_text: Mapped[str] = mapped_column(Text)
    is_transcription: Mapped[bool]
    adapted_text: Mapped[str | None] = mapped_column(Text)
    # One of the two. They belong to the ai and files modules, so they are not database links.
    source_message_id: Mapped[UUID | None]
    source_file_id: Mapped[UUID | None]
    dish_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("brands_dishes.id", ondelete="SET NULL"), index=True
    )


class BrandVersionRecord(RecordMixin, Base):
    """Only ever added, never changed."""

    __tablename__ = "brands_versions"
    # Its index also finds the versions of a brand.
    __table_args__ = (UniqueConstraint("brand_id", "number"),)

    brand_id: Mapped[UUID] = mapped_column(ForeignKey("brands_brands.id", ondelete="CASCADE"))
    number: Mapped[int]
    actor_type: Mapped[str] = mapped_column(String(20))
    # The whole brand with its dishes, so later changes to the other tables do not affect it.
    content: Mapped[dict[str, Any]] = mapped_column(JSON)
