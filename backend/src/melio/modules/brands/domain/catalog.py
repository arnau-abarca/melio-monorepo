"""The fixed lists in section 6 of the spec (task 2.1, FR-11).

HQ will classify restaurants with the same lists, so values are only ever added, never
renamed.
"""

from dataclasses import dataclass
from enum import StrEnum

from melio.kernel.errors import ValidationFailedError


class Cuisine(StrEnum):
    SPANISH = "Spanish"
    CATALAN = "Catalan"
    ITALIAN = "Italian"
    MEXICAN = "Mexican"
    LATIN_AMERICAN = "Latin American"
    AMERICAN = "American"
    JAPANESE = "Japanese"
    CHINESE = "Chinese"
    KOREAN = "Korean"
    THAI = "Thai"
    INDIAN = "Indian"
    MIDDLE_EASTERN = "Middle Eastern"
    GREEK = "Greek"
    MEDITERRANEAN = "Mediterranean"
    HAWAIIAN = "Hawaiian"
    OTHER = "other"


class FoodFormat(StrEnum):
    BURGERS = "burgers"
    PIZZA = "pizza"
    TACOS_AND_BURRITOS = "tacos and burritos"
    BOWLS = "bowls"
    SALADS = "salads"
    SANDWICHES_AND_WRAPS = "sandwiches and wraps"
    PASTA = "pasta"
    SUSHI = "sushi"
    NOODLES = "noodles"
    RICE_DISHES = "rice dishes"
    CHICKEN = "chicken"
    TAPAS = "tapas"
    BREAKFAST_AND_BRUNCH = "breakfast and brunch"
    DESSERTS = "desserts"
    OTHER = "other"


class Equipment(StrEnum):
    OVEN = "oven"
    PIZZA_OVEN = "pizza oven"
    GRILL = "grill"
    GRIDDLE = "griddle"
    FRYER = "fryer"
    STOVETOP = "stovetop"
    WOK = "wok"
    STEAMER = "steamer"
    RICE_COOKER = "rice cooker"
    BLENDER = "blender"
    COLD_PREPARATION_AREA = "cold preparation area"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Choice[T: StrEnum]:
    """A value from one of the lists. `other` always says what it is, and only `other` does."""

    value: T
    description: str | None = None

    def __post_init__(self) -> None:
        description = " ".join((self.description or "").split()) or None
        field = type(self.value).__name__
        if self.value.value == "other" and description is None:
            raise ValidationFailedError(
                f"{field}: other needs a short description",
                code="description_required",
                details={"list": field},
            )
        if self.value.value != "other" and description is not None:
            raise ValidationFailedError(
                f"{field}: only other has a description",
                code="description_not_allowed",
                details={"list": field},
            )
        if description is not None and len(description) > 100:
            raise ValidationFailedError(
                f"{field}: the description is longer than 100 characters",
                code="description_too_long",
                details={"list": field},
            )
        object.__setattr__(self, "description", description)


def choose[T: StrEnum](options: type[T], value: str, description: str | None = None) -> Choice[T]:
    """Checks text, such as what the agent sends, against a list."""
    try:
        chosen = options(value)
    except ValueError:
        raise ValidationFailedError(
            f"This value is not in the {options.__name__} list",
            code="not_in_list",
            details={"list": options.__name__, "allowed": [option.value for option in options]},
        ) from None
    return Choice(chosen, description)
