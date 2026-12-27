"""What a brand still needs (task 3.5)."""

from collections.abc import Callable
from dataclasses import replace
from uuid import uuid7

import pytest

from melio.kernel.cities import City
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.checklist import Item, Stage, missing_items
from melio.modules.brands.domain.details import Color, Identity, Strategy
from melio.modules.brands.domain.menu import DesiredEarnings, DishUpdate
from tests.unit.test_brand import GREEK, TACOS, make
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros, new_dish, with_menu

WRITTEN_CONCEPT = [
    Item.MAIN_CUISINE, Item.FOOD_FORMAT, Item.NAME, Item.IDENTITY, Item.POSITIONING,
    Item.VALUE_PROPOSITION, Item.MENU,
]  # fmt: skip
ONLY_CONFIRMATION = [Item.CITY, Item.DESIRED_EARNINGS, Item.LOGO, Item.AUDIENCE]


def complete() -> Brand:
    brand = with_menu(1000, 1100, 1200, 1300)
    brand.main_cuisine, brand.food_format = GREEK, TACOS
    brand.city = City.from_text("Barcelona")
    brand.identity = Identity(
        name=said("Opa Güey"),
        story=estimated("Two grandmothers meet."),
        tone_of_voice=estimated("Cheeky"),
        colors=estimated((Color("#FF6600"),)),
        typography=estimated("Rounded"),
    )
    brand.strategy = Strategy(
        positioning=estimated("Fun and quick"), value_proposition=estimated("Two cuisines in one")
    )
    brand.set_desired_earnings(DesiredEarnings(euros(150)))
    brand.logo_file_id = uuid7()
    return brand


def codes(brand: Brand, stage: Stage, *, audience_answered: bool = True) -> list[Item]:
    return [item.code for item in missing_items(brand, stage, audience_answered=audience_answered)]


def label(brand: Brand) -> str:
    """Of the only thing missing."""
    [item] = missing_items(brand, Stage.CONFIRMATION, audience_answered=True)
    return item.label


def test_an_empty_brand_needs_everything() -> None:
    assert codes(make(), Stage.WRITTEN_CONCEPT) == WRITTEN_CONCEPT
    everything = [*WRITTEN_CONCEPT, *ONLY_CONFIRMATION]
    assert codes(make(), Stage.CONFIRMATION, audience_answered=False) == everything
    assert set(everything) == set(Item)


def test_the_codes_do_not_change() -> None:
    assert [item.value for item in Item] == [
        "main_cuisine", "food_format", "name", "identity", "positioning", "value_proposition",
        "menu", "city", "desired_earnings", "logo", "audience",
    ]  # fmt: skip


def _without_cuisine(brand: Brand) -> None:
    brand.main_cuisine = None


def _without_format(brand: Brand) -> None:
    brand.food_format = None


def _without_name(brand: Brand) -> None:
    brand.identity = replace(brand.identity, name=None)


def _without_identity(brand: Brand) -> None:
    brand.identity = Identity(name=brand.identity.name)


def _without_positioning(brand: Brand) -> None:
    brand.strategy = replace(brand.strategy, positioning=None)


def _without_value_proposition(brand: Brand) -> None:
    brand.strategy = replace(brand.strategy, value_proposition=None)


def _without_menu(brand: Brand) -> None:
    brand.dishes = ()


def _without_city(brand: Brand) -> None:
    brand.city = None


def _without_earnings(brand: Brand) -> None:
    brand.desired_earnings = None


def _without_logo(brand: Brand) -> None:
    brand.logo_file_id = None


@pytest.mark.parametrize(
    ("item", "empty"),
    [
        (Item.MAIN_CUISINE, _without_cuisine),
        (Item.FOOD_FORMAT, _without_format),
        (Item.NAME, _without_name),
        (Item.IDENTITY, _without_identity),
        (Item.POSITIONING, _without_positioning),
        (Item.VALUE_PROPOSITION, _without_value_proposition),
        (Item.MENU, _without_menu),
        (Item.CITY, _without_city),
        (Item.DESIRED_EARNINGS, _without_earnings),
        (Item.LOGO, _without_logo),
    ],
)
def test_each_item_is_missing_until_it_is_filled_in(
    item: Item, empty: Callable[[Brand], None]
) -> None:
    brand = complete()
    empty(brand)
    assert codes(brand, Stage.CONFIRMATION) == [item]
    # City, earnings and logo do not stop the creator from accepting the concept (C9).
    assert codes(brand, Stage.WRITTEN_CONCEPT) == ([item] if item in WRITTEN_CONCEPT else [])
    assert codes(complete(), Stage.CONFIRMATION) == []


def test_the_audience_is_only_needed_to_confirm() -> None:
    brand = complete()
    assert codes(brand, Stage.CONFIRMATION, audience_answered=False) == [Item.AUDIENCE]
    assert codes(brand, Stage.CONFIRMATION, audience_answered=True) == []
    assert codes(brand, Stage.WRITTEN_CONCEPT, audience_answered=False) == []


def test_the_identity_says_which_parts_are_missing() -> None:
    brand = complete()
    brand.identity = replace(brand.identity, colors=None, typography=None)
    assert label(brand) == "Identity: colors, typography"
    brand.update_details(identity=Identity(colors=said((Color("#000000"),))))
    assert label(brand) == "Identity: typography"


def test_a_menu_needs_four_dishes_with_a_price() -> None:
    brand = complete()
    brand.remove_dish(brand.dishes[0].id)
    assert label(brand) == "Menu: dishes to add: 1"
    brand.add_dish(new_dish("Without a price"))
    assert label(brand) == "Menu: dishes without a price: 1"
    brand.remove_dish(brand.dishes[0].id)
    assert label(brand) == "Menu: dishes to add: 1, dishes without a price: 1"
    brand.add_dish(new_dish("Another", 900))
    brand.change_dish(brand.dishes[2].id, DishUpdate(price=said(euros(900))))
    assert codes(brand, Stage.CONFIRMATION) == []


@pytest.mark.parametrize("answer", [DesiredEarnings(None), DesiredEarnings(euros(0))])
def test_not_sure_and_nothing_are_answers(answer: DesiredEarnings) -> None:
    brand = complete()
    brand.desired_earnings = answer
    assert codes(brand, Stage.CONFIRMATION) == []


def test_an_amount_for_every_dish_is_also_an_answer() -> None:
    brand = complete()
    brand.desired_earnings = None
    *most, last = brand.dishes
    for dish in most:
        brand.set_dish_earnings(dish.id, euros(200))
    assert codes(brand, Stage.CONFIRMATION) == [Item.DESIRED_EARNINGS]
    brand.set_dish_earnings(last.id, euros(200))
    assert codes(brand, Stage.CONFIRMATION) == []


def test_the_logo_and_packaging_ideas_are_never_required() -> None:
    brand = complete()
    assert (brand.identity.logo_idea, brand.identity.packaging_idea) == (None, None)
    assert codes(brand, Stage.WRITTEN_CONCEPT) == codes(brand, Stage.CONFIRMATION) == []
