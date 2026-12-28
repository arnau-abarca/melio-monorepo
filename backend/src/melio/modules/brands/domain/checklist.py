"""What a brand still needs (task 3.5, FR-16 and FR-27).

The creator, the agent and HQ all get their list from `missing_items`.
"""

from dataclasses import dataclass
from enum import StrEnum

from melio.kernel.errors import ConflictError
from melio.modules.brands.domain.brand import Brand


class Stage(StrEnum):
    WRITTEN_CONCEPT = "written_concept"  # before the creator accepts it (C9)
    CONFIRMATION = "confirmation"  # everything above, and more


class Item(StrEnum):
    """Codes are part of the API: add new ones, but never rename them."""

    MAIN_CUISINE = "main_cuisine"
    FOOD_FORMAT = "food_format"
    NAME = "name"
    IDENTITY = "identity"
    POSITIONING = "positioning"
    VALUE_PROPOSITION = "value_proposition"
    MENU = "menu"
    CITY = "city"
    DESIRED_EARNINGS = "desired_earnings"
    LOGO = "logo"
    AUDIENCE = "audience"


@dataclass(frozen=True, slots=True)
class MissingItem:
    code: Item
    label: str  # in English, and says which part is missing. It can change; the code cannot.


def missing_items(
    brand: Brand, stage: Stage, *, audience_answered: bool = False
) -> tuple[MissingItem, ...]:
    """In the order in which they are normally filled in. Empty when the stage is complete.

    The audience answers are in the creator's profile, so the caller says whether both the
    follower range and the main audience city (or "not sure") are there (FR-2). They only
    count for confirmation.
    """
    # What is missing from each item, or nothing if it is complete.
    labels: dict[Item, str | None] = {
        Item.MAIN_CUISINE: None if brand.main_cuisine else "Main cuisine",
        Item.FOOD_FORMAT: None if brand.food_format else "Food format",
        Item.NAME: None if brand.identity.name else "Brand name",
        Item.IDENTITY: _missing_identity(brand),
        Item.POSITIONING: None if brand.strategy.positioning else "Positioning",
        Item.VALUE_PROPOSITION: None if brand.strategy.value_proposition else "Value proposition",
        Item.MENU: _missing_menu(brand),
    }
    if stage is Stage.CONFIRMATION:
        labels |= {
            Item.CITY: None if brand.city else "City",
            Item.DESIRED_EARNINGS: None
            if _earnings_answered(brand)
            else 'Desired earnings per dish sold, or "not sure"',
            Item.LOGO: None if brand.logo_file_id else "Logo",
            Item.AUDIENCE: None
            if audience_answered
            else 'Follower range and main audience city, or "not sure"',
        }
    return tuple(MissingItem(item, label) for item, label in labels.items() if label)


def check_complete(missing: tuple[MissingItem, ...], *, code: str, message: str) -> None:
    """Refuses with the list of what is missing, if there is anything."""
    if missing:
        raise ConflictError(
            message,
            code=code,
            details={"missing": [{"code": m.code.value, "label": m.label} for m in missing]},
        )


def _missing_identity(brand: Brand) -> str | None:
    """The name is an item of its own, because the logos need it."""
    parts = {
        "story": brand.identity.story,
        "tone of voice": brand.identity.tone_of_voice,
        "colors": brand.identity.colors,
        "typography": brand.identity.typography,
    }
    missing = [name for name, value in parts.items() if value is None]
    return f"Identity: {', '.join(missing)}" if missing else None


def _missing_menu(brand: Brand) -> str | None:
    unpriced = sum(dish.price is None for dish in brand.dishes)
    missing = []
    if brand.missing_dishes:
        missing.append(f"dishes to add: {brand.missing_dishes}")
    if unpriced:
        missing.append(f"dishes without a price: {unpriced}")
    return f"Menu: {', '.join(missing)}" if missing else None


def _earnings_answered(brand: Brand) -> bool:
    """For the whole menu, or dish by dish: then there is nothing left to ask (FR-8)."""
    return brand.desired_earnings is not None or (
        bool(brand.dishes) and all(dish.own_earnings is not None for dish in brand.dishes)
    )
