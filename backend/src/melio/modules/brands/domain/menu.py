"""Dishes and what the creator would like to earn (tasks 3.2 to 3.4, FR-16, FR-18, FR-20 to 22)."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import ClassVar
from uuid import UUID

from melio.kernel.money import Money
from melio.modules.brands.domain.checks import checked_list, checked_text, invalid
from melio.modules.brands.domain.details import Detail, check_detail

MIN_DISHES = 4  # fewer are fine in a draft, but some are still missing
MAX_DISHES = 8
MAX_INGREDIENTS = 40  # a dish that combines others lists all of theirs, sauces included
CURRENCY = "EUR"
# €200: above any real delivery dish, and low enough to catch amounts sent 100 times too big,
# such as €800 for an €8 burger.
MAX_AMOUNT = Money(amount_minor=20_000, currency=CURRENCY)


def _checked_amount(amount: Money, field: str, *, lowest: int) -> Money:
    if amount.currency != CURRENCY:
        raise invalid("wrong_currency", "Amounts are in euros", field)
    if not lowest <= amount.amount_minor <= MAX_AMOUNT.amount_minor:
        lowest_euros, highest_euros = lowest / 100, MAX_AMOUNT.amount_minor / 100
        raise invalid(
            "amount_out_of_range",
            f"The amount must be between €{lowest_euros:.2f} and €{highest_euros:.2f}",
            field,
        )
    return amount


@dataclass(frozen=True, slots=True, kw_only=True)
class DishUpdate:
    """What changes in a dish. Empty means "nothing new"."""

    name: Detail[str] | None = None
    description: Detail[str] | None = None
    main_ingredients: Detail[tuple[str, ...]] | None = None
    price: Detail[Money] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Dish:
    # True of every price until real kitchen costs are known (FR-18).
    price_is_indicative: ClassVar[bool] = True
    price_includes_vat: ClassVar[bool] = True

    id: UUID
    name: Detail[str]
    description: Detail[str] | None = None
    main_ingredients: Detail[tuple[str, ...]] | None = None
    price: Detail[Money] | None = None
    # Only if the creator wants a different amount for this dish. It is always their answer,
    # so it is never an estimate.
    own_earnings: Money | None = None

    def __post_init__(self) -> None:
        check_detail(self, "name", self.name, lambda v: checked_text(v, "dish_name", limit=100))
        check_detail(
            self, "description", self.description,
            lambda v: checked_text(v, "dish_description", limit=500),
        )  # fmt: skip
        check_detail(
            self, "main_ingredients", self.main_ingredients,
            lambda v: checked_list(v, "main_ingredients", limit=MAX_INGREDIENTS),
        )  # fmt: skip
        check_detail(self, "price", self.price, lambda v: _checked_amount(v, "price", lowest=1))
        if self.own_earnings is not None:
            _checked_amount(self.own_earnings, "desired_earnings", lowest=0)


@dataclass(frozen=True, slots=True)
class DesiredEarnings:
    """The creator's answer for the whole menu, per dish sold. No amount means "I'm not sure".

    A brand without this record has not been asked yet, which is a different thing.
    """

    amount: Money | None

    def __post_init__(self) -> None:
        if self.amount is not None:
            _checked_amount(self.amount, "desired_earnings", lowest=0)

    @property
    def not_sure(self) -> bool:
        return self.amount is None


def percentage_of_price(earnings: Money | None, dish: Dish) -> Decimal | None:
    """With one decimal. Always worked out from the current price, so it is never stored."""
    if earnings is None or dish.price is None:
        return None
    share = Decimal(100 * earnings.amount_minor) / dish.price.value.amount_minor
    return share.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def average_price(dishes: Sequence[Dish]) -> Money | None:
    """Of the dishes that have a price, to the nearest cent. None if no dish has one."""
    prices = [dish.price.value.amount_minor for dish in dishes if dish.price is not None]
    if not prices:
        return None
    # Whole numbers only: half a cent goes up.
    cents = (2 * sum(prices) + len(prices)) // (2 * len(prices))
    return Money(amount_minor=cents, currency=CURRENCY)
