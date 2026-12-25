"""The brand and its restaurant concept (task 2.2, FR-9 to FR-12)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from melio.kernel.cities import City, Market
from melio.kernel.errors import ConflictError, ValidationFailedError
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat


class BrandStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConceptUpdate:
    """What is known about the concept after a message. Empty means "nothing new".

    The two cuisines go together: a new main cuisine without a secondary one means the
    idea is no longer a fusion.
    """

    original_words: str
    main_cuisine: Choice[Cuisine] | None = None
    secondary_cuisine: Choice[Cuisine] | None = None
    food_format: Choice[FoodFormat] | None = None
    summary: str | None = None
    city: City | None = None


def _invalid(code: str, message: str, field: str) -> ValidationFailedError:
    return ValidationFailedError(message, code=code, details={"field": field})


def _same(one: Choice[Cuisine], two: Choice[Cuisine]) -> bool:
    # Two different "other" cuisines can still be a fusion.
    return one.value is two.value and (
        (one.description or "").casefold() == (two.description or "").casefold()
    )


@dataclass(slots=True, kw_only=True)
class Brand:
    id: UUID
    creator_id: UUID
    status: BrandStatus = BrandStatus.DRAFT
    main_cuisine: Choice[Cuisine] | None = None
    secondary_cuisine: Choice[Cuisine] | None = None
    food_format: Choice[FoodFormat] | None = None
    summary: str | None = None
    # Everything the creator said about the concept, oldest first. Never removed.
    original_words: tuple[str, ...] = ()
    # The city given for the brand or, if there is none, the one in the creator's profile.
    city: City | None = None
    city_from_profile: bool = True
    created_at: datetime

    @classmethod
    def create(
        cls, *, id: UUID, creator_id: UUID, profile_city: City | None, now: datetime
    ) -> Self:
        return cls(id=id, creator_id=creator_id, city=profile_city, created_at=now)

    @property
    def market(self) -> Market | None:
        """Always worked out from the city. The specific city is what we keep."""
        return self.city.market if self.city else None

    @property
    def is_fusion(self) -> bool:
        return self.secondary_cuisine is not None

    @property
    def missing_from_concept(self) -> tuple[str, ...]:
        """What the restaurant concept still needs, most important first."""
        needed = {
            "main_cuisine": self.main_cuisine,
            "food_format": self.food_format,
            "city": self.city,
            "summary": self.summary,
        }
        return tuple(name for name, value in needed.items() if value is None)

    def update_concept(self, update: ConceptUpdate) -> bool:
        """Returns whether the cuisine or the format changed. A wrong update changes nothing."""
        self._check_editable()
        words = update.original_words.strip()
        if not words:
            raise _invalid(
                "original_words_required", "The creator's words are required", "original_words"
            )
        main = update.main_cuisine or self.main_cuisine
        secondary = update.secondary_cuisine
        if update.main_cuisine is None and secondary is None:
            secondary = self.secondary_cuisine
        food_format = update.food_format or self.food_format
        if main is None and secondary is not None:
            raise _invalid(
                "main_cuisine_required", "A fusion needs a main cuisine first", "main_cuisine"
            )
        if main is not None and secondary is not None and _same(main, secondary):
            raise _invalid(
                "cuisine_repeated",
                "The secondary cuisine cannot repeat the main one",
                "secondary_cuisine",
            )
        if main is None and food_format is None:
            raise _invalid(
                "concept_unknown", "A cuisine or a food format is needed", "main_cuisine"
            )
        summary = " ".join((update.summary or "").split()) or self.summary
        if summary is not None and len(summary) > 300:
            raise _invalid(
                "summary_too_long", "The summary must be one sentence, up to 300 characters",
                "summary",
            )  # fmt: skip

        city = update.city
        if city is not None and max(len(city.as_written), len(city.standard)) > 100:
            raise _invalid("city_too_long", "The city has at most 100 characters", "city")

        before = (self.main_cuisine, self.secondary_cuisine, self.food_format)
        self.main_cuisine, self.secondary_cuisine, self.food_format = main, secondary, food_format
        self.summary = summary
        if words not in self.original_words:
            self.original_words = (*self.original_words, words)
        if city is not None:
            self.city, self.city_from_profile = city, False
        return before != (main, secondary, food_format)

    def follow_profile_city(self, profile_city: City | None) -> None:
        """The creator corrected their profile. A city given for the brand itself wins."""
        if self.status is BrandStatus.DRAFT and self.city_from_profile:
            self.city = profile_city

    def _check_editable(self) -> None:
        if self.status is not BrandStatus.DRAFT:
            raise ConflictError("A confirmed brand cannot be changed", code="brand_confirmed")
