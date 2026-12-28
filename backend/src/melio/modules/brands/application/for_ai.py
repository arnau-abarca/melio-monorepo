"""How the agent sees a brand (tasks 3.9 and 3.10).

Amounts are in euros, as in its actions.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self
from uuid import UUID

from melio.infra.context import Context
from melio.kernel.money import Money
from melio.modules import partners
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.catalog import Choice
from melio.modules.brands.domain.checklist import Stage, missing_items
from melio.modules.brands.domain.details import Color, Complexity, Detail, known_details
from melio.modules.brands.domain.menu import Dish
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandForAi:
    """Everything known about the brand, and what it still needs. Never an ID.

    Only the concept shows what is empty; `still_missing` covers the rest.
    """

    still_missing: Mapping[str, Mapping[str, str]]
    restaurant_concept: Mapping[str, str | None]
    brand: Mapping[str, Any]
    menu: list[dict[str, Any]]
    recipes: list[dict[str, Any]]  # without their text, which is already in the conversation
    desired_earnings: float | str

    @classmethod
    def of(cls, brand: Brand, *, audience_answered: bool) -> Self:
        return cls(
            still_missing=missing_for_ai(brand, audience_answered=audience_answered),
            restaurant_concept=concept_for_ai(brand),
            brand=_with_estimates(known_details(brand.identity, brand.strategy, brand.production)),
            menu=[_dish(brand, dish) for dish in brand.dishes],
            recipes=recipes_for_ai(brand),
            desired_earnings=_menu_earnings(brand),
        )


async def get_brand_for_ai(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> BrandForAi:
    brand = await BrandRepository(ctx.session).get(brand_id, creator_id=creator_id)
    answered = await partners.has_answered_audience(ctx, creator_id)
    return BrandForAi.of(brand, audience_answered=answered)


def missing_for_ai(brand: Brand, *, audience_answered: bool) -> dict[str, dict[str, str]]:
    """First what the written concept needs, and then what else is needed to confirm."""
    written = {i.code.value: i.label for i in missing_items(brand, Stage.WRITTEN_CONCEPT)}
    everything = missing_items(brand, Stage.CONFIRMATION, audience_answered=audience_answered)
    confirmation = {i.code.value: i.label for i in everything if i.code.value not in written}
    if brand.summary is None:
        # The agent writes it (FR-9), but it does not stop the creator from confirming (FR-27).
        written["summary"] = "One-sentence summary"
    return {Stage.WRITTEN_CONCEPT.value: written, Stage.CONFIRMATION.value: confirmation}


def concept_for_ai(brand: Brand) -> dict[str, str | None]:
    return {
        "main_cuisine": _readable(brand.main_cuisine),
        "secondary_cuisine": _readable(brand.secondary_cuisine),
        "food_format": _readable(brand.food_format),
        "summary": brand.summary,
        "city": brand.city.standard if brand.city else None,
    }


def earnings_for_ai(brand: Brand) -> dict[str, Any]:
    """The answer for the menu, and what it means for each dish (FR-20 to FR-22)."""
    return {
        "menu": _menu_earnings(brand),
        "dishes": [
            {"dish": dish.name.value, **_dish_earnings(brand, dish)} for dish in brand.dishes
        ],
    }


def recipes_for_ai(brand: Brand) -> list[dict[str, Any]]:
    names = {dish.id: dish.name.value for dish in brand.dishes}
    return [
        {
            "name": recipe.name,
            "dish": names[recipe.dish_id] if recipe.dish_id is not None else None,
            "has_adapted_version": recipe.adapted_text is not None,
        }
        for recipe in brand.recipes
    ]


def _menu_earnings(brand: Brand) -> float | str:
    answer = brand.desired_earnings
    if answer is None:
        return "not asked"
    return _euros(answer.amount) if answer.amount is not None else "not sure"


def _dish_earnings(brand: Brand, dish: Dish) -> dict[str, Any]:
    earnings, percentage = brand.earnings_for(dish), brand.earnings_percentage(dish)
    values: dict[str, Any] = {}
    if dish.price is not None:
        values["price"] = _euros(dish.price.value)
    if earnings is not None:
        values["desired_earnings"] = _euros(earnings)
    if percentage is not None:
        values["percentage_of_price"] = float(percentage)
    if dish.own_earnings is not None:
        values["has_its_own_amount"] = True  # kept when the one for the menu changes
    return values


def _dish(brand: Brand, dish: Dish) -> dict[str, Any]:
    return _with_estimates(known_details(dish)) | _dish_earnings(brand, dish)


def _with_estimates(details: Mapping[str, Detail[Any]]) -> dict[str, Any]:
    known: dict[str, Any] = {name: _plain(detail.value) for name, detail in details.items()}
    if estimates := [name for name, detail in details.items() if detail.is_estimate]:
        known["your_estimates"] = estimates  # the creator has not said or approved these
    return known


def _plain(value: Any) -> Any:
    match value:
        case tuple():
            return [_plain(item) for item in value]
        case Color():
            return f"{value.hex} {value.name}" if value.name else value.hex
        case Choice():
            return _readable(value)
        case Complexity():
            return f"{value.level.value}: {value.reason}"
        case Money():
            return _euros(value)
        case _:
            return value


def _readable[T: StrEnum](choice: Choice[T] | None) -> str | None:
    if choice is None or choice.description is None:
        return choice.value.value if choice else None
    return f"{choice.value.value}: {choice.description}"


def _euros(money: Money) -> float:
    return money.amount_minor / 100  # only to show it: nothing is calculated with it
