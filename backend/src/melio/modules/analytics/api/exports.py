"""The columns of the HQ exports (tasks 6.6 and 6.7, FR-29 and FR-30).

The values come from the same shapes as the HQ brand view, so both always say the same.
"""

from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal
from enum import StrEnum

from melio.infra.csv_files import Cell, to_csv
from melio.kernel.money import Money
from melio.modules import brands, partners
from melio.modules.analytics.application.brands import HqBrand
from melio.modules.analytics.application.creators import HqCreator


class ExportLevel(StrEnum):
    BRAND = "brand"
    DISH = "dish"


def _euros(money: Money | None) -> Decimal | None:
    return Decimal(money.amount_minor).scaleb(-2) if money else None


def _choice(
    choice: brands.CuisineOut | brands.FoodFormatOut | brands.EquipmentOut | None,
) -> str | None:
    if choice is None:
        return None
    return f"{choice.value}: {choice.description}" if choice.description else choice.value.value


def _joined(values: Iterable[str | None] | None) -> str | None:
    return ", ".join(value for value in values if value) if values else None


def _audience(creator: partners.Creator) -> str | None:
    audience = creator.main_audience
    if audience is None:
        return None
    return audience.city.standard if audience.city else "not sure"


# In both exports: which brand it is, and what HQ compares with the restaurants.
_COMMON: dict[str, Callable[[HqBrand, brands.BrandContentOut], Cell]] = {
    "Brand ID": lambda found, _: str(found.brand.id),
    "Brand": lambda _, brand: brand.identity.name,
    "Status": lambda _, brand: brand.status,
    "Created (UTC)": lambda found, _: found.brand.created_at,
    "Main cuisine": lambda _, brand: _choice(brand.main_cuisine),
    "Secondary cuisine": lambda _, brand: _choice(brand.secondary_cuisine),
    "Food format": lambda _, brand: _choice(brand.food_format),
    "City": lambda _, brand: brand.city.standard if brand.city else None,
    "Market": lambda _, brand: brand.city.market if brand.city else None,
    "Creator email": lambda found, _: found.creator.email,
    "Social platform": lambda found, _: found.creator.social_account.platform,
    "Social account": lambda found, _: found.creator.social_account.handle,
    "Internal tester": lambda found, _: found.creator.is_internal_tester,
}

_BRAND: dict[str, Callable[[HqBrand, brands.BrandContentOut], Cell]] = {
    **_COMMON,
    "Creator name": lambda found, _: found.creator.name,
    "Follower range": lambda found, _: found.creator.follower_range,
    "Main audience city": lambda found, _: _audience(found.creator),
    "Conversation started (UTC)": lambda found, _: found.conversation.started_at,
    "Concept accepted (UTC)": lambda found, _: found.brand.concept_accepted_at,
    "Summary": lambda _, brand: brand.summary,
    "Dishes": lambda _, brand: len(brand.dishes),
    "Average indicative price, VAT included (€)": lambda _, brand: _euros(brand.average_dish_price),
    "Desired earnings for the menu: answer": lambda _, brand: brand.desired_earnings.answer,
    "Desired earnings per dish sold, not agreed (€)": lambda _, brand: _euros(
        brand.desired_earnings.amount
    ),
    "Equipment": lambda _, brand: _joined(map(_choice, brand.production.equipment or [])),
    "Techniques": lambda _, brand: _joined(brand.production.techniques),
    "Complexity": lambda _, brand: (
        brand.production.complexity.level if brand.production.complexity else None
    ),
    "Complexity reason": lambda _, brand: (
        brand.production.complexity.reason if brand.production.complexity else None
    ),
    "Target customer": lambda _, brand: brand.strategy.target_customer,
    "Positioning": lambda _, brand: brand.strategy.positioning,
    "Value proposition": lambda _, brand: brand.strategy.value_proposition,
    "Story": lambda _, brand: brand.identity.story,
    "Tone of voice": lambda _, brand: brand.identity.tone_of_voice,
    "Colors": lambda _, brand: _joined(
        f"{color.name} {color.hex}" if color.name else color.hex
        for color in brand.identity.colors or []
    ),
    "Typography": lambda _, brand: brand.identity.typography,
    "Logo idea": lambda _, brand: brand.identity.logo_idea,
    "Packaging idea": lambda _, brand: brand.identity.packaging_idea,
    "Logo chosen": lambda _, brand: brand.logo_file_id is not None,
    "Estimated by the assistant": lambda _, brand: _joined(brand.estimated_fields),
}


def _earnings_answer(brand: brands.BrandContentOut, dish: brands.DishOut) -> str:
    return "amount" if dish.desired_earnings else brand.desired_earnings.answer


_DISH: dict[str, Callable[[brands.BrandContentOut, int, brands.DishOut], Cell]] = {
    "Position on the menu": lambda _, position, __: position,
    "Dish": lambda _, __, dish: dish.name,
    "Description": lambda _, __, dish: dish.description,
    "Main ingredients": lambda _, __, dish: _joined(dish.main_ingredients),
    "Indicative price, VAT included (€)": lambda _, __, dish: _euros(dish.price),
    "Desired earnings: answer": lambda brand, _, dish: _earnings_answer(brand, dish),
    "Desired earnings per dish sold, not agreed (€)": lambda _, __, dish: _euros(
        dish.desired_earnings
    ),
    "Own amount for this dish": lambda _, __, dish: dish.has_own_earnings,
    "Desired earnings (% of the price)": lambda _, __, dish: (
        Decimal(str(dish.earnings_percentage)) if dish.earnings_percentage is not None else None
    ),
    "Recipe": lambda brand, _, dish: any(r.dish_id == dish.id for r in brand.recipes),
    "Estimated by the assistant": lambda _, __, dish: _joined(dish.estimated_fields),
}


def brands_to_csv(found: Sequence[HqBrand], level: ExportLevel) -> bytes:
    """One row per brand, or one per dish: there, a brand without dishes has none."""
    whole = [(one, brands.BrandContentOut.from_brand(one.brand)) for one in found]
    if level is ExportLevel.BRAND:
        rows = ([column(one, brand) for column in _BRAND.values()] for one, brand in whole)
        return to_csv(list(_BRAND), rows)
    rows = (
        [column(one, brand) for column in _COMMON.values()]
        + [column(brand, position, dish) for column in _DISH.values()]
        for one, brand in whole
        for position, dish in enumerate(brand.dishes, start=1)
    )
    return to_csv([*_COMMON, *_DISH], rows)


_CREATOR: dict[str, Callable[[HqCreator], Cell]] = {
    "Creator ID": lambda found: str(found.creator.id),
    "Email": lambda found: found.creator.email,
    "Name": lambda found: found.creator.name,
    "Social platform": lambda found: found.creator.social_account.platform,
    "Social account": lambda found: found.creator.social_account.handle,
    "City": lambda found: found.creator.city.standard if found.creator.city else None,
    "Market": lambda found: found.creator.city.market if found.creator.city else None,
    "Follower range": lambda found: found.creator.follower_range,
    "Main audience city": lambda found: _audience(found.creator),
    "Brands": lambda found: found.brands.total,
    "Confirmed brands": lambda found: found.brands.confirmed,
    "Internal tester": lambda found: found.creator.is_internal_tester,
    "Created (UTC)": lambda found: found.creator.created_at,
    "Last activity (UTC)": lambda found: found.creator.last_activity_at,
    "Privacy notice accepted": lambda found: (
        found.creator.privacy.version if found.creator.privacy else None
    ),
    "Privacy notice accepted on (UTC)": lambda found: (
        found.creator.privacy.accepted_at if found.creator.privacy else None
    ),
}


def creators_to_csv(found: Iterable[HqCreator]) -> bytes:
    return to_csv(list(_CREATOR), ([column(one) for column in _CREATOR.values()] for one in found))
