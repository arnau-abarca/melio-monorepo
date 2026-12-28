"""What HQ can filter brands by (task 6.4, FR-30)."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from melio.kernel.cities import City
from melio.modules.brands.domain.brand import BrandStatus
from melio.modules.brands.domain.catalog import Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.checks import invalid
from melio.modules.brands.domain.details import ComplexityLevel


class EarningsAnswer(StrEnum):
    """What the creator has said about their desired earnings, for the menu or for any dish."""

    AMOUNT = "amount"
    NOT_SURE = "not_sure"  # for the menu. A dish can still have its own amount.
    NOT_ASKED = "not_asked"  # neither for the menu nor for any dish


@dataclass(frozen=True, slots=True, kw_only=True)
class Range[T: (int, date)]:
    """Both ends are included, and an empty one means no limit."""

    lowest: T | None = None
    highest: T | None = None

    def check(self, field: str) -> None:
        if self.lowest is not None and self.highest is not None and self.lowest > self.highest:
            raise invalid("range_reversed", "The range ends before it starts", field)


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandFilters:
    """A brand must meet all of them. An empty one is not applied."""

    city: City | None = None  # by its standard name
    cuisine: Cuisine | None = None  # main or secondary
    food_format: FoodFormat | None = None
    equipment: tuple[Equipment, ...] = ()  # any of these
    average_price: Range[int] = Range()  # in cents
    earnings: Range[int] = Range()  # in cents: the amount for the menu or for any dish
    earnings_answer: EarningsAnswer | None = None
    complexity: ComplexityLevel | None = None
    status: BrandStatus | None = None
    created: Range[date] = Range()  # UTC days

    def __post_init__(self) -> None:
        self.average_price.check("average_price")
        self.earnings.check("desired_earnings")
        self.created.check("created")


NO_FILTERS = BrandFilters()
