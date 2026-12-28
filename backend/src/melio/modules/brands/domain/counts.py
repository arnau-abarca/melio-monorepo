"""How many concepts there are of each kind (task 6.10, FR-31)."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from melio.modules.brands.domain.catalog import Cuisine, FoodFormat


@dataclass(frozen=True, slots=True, kw_only=True)
class ConceptGroup:
    """Concepts that have all of this in common. None: not known yet."""

    main_cuisine: Cuisine | None
    secondary_cuisine: Cuisine | None
    food_format: FoodFormat | None
    city: str | None  # the standard name
    concepts: int

    @property
    def cuisines(self) -> tuple[Cuisine, ...]:
        """Empty: not known yet. Two: a fusion, which is the same one whichever comes first."""
        found = [c for c in (self.main_cuisine, self.secondary_cuisine) if c is not None]
        return tuple(sorted(found, key=list(Cuisine).index))


type CuisineAndCity = tuple[tuple[Cuisine, ...], str | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class ConceptCounts:
    """Each concept is in one group of each list, so both add up to the total."""

    total: int
    by_cuisine_and_city: list[tuple[CuisineAndCity, int]]  # most frequent first
    by_food_format: list[tuple[FoodFormat | None, int]]  # most frequent first

    @classmethod
    def of(cls, groups: Iterable[ConceptGroup]) -> Self:
        cuisines: Counter[CuisineAndCity] = Counter()
        formats: Counter[FoodFormat | None] = Counter()
        for group in groups:
            cuisines[group.cuisines, group.city] += group.concepts
            formats[group.food_format] += group.concepts
        return cls(
            total=formats.total(),
            by_cuisine_and_city=sorted(
                cuisines.items(), key=lambda item: (-item[1], item[0][0], item[0][1] or "")
            ),
            by_food_format=sorted(formats.items(), key=lambda item: (-item[1], item[0] or "")),
        )
