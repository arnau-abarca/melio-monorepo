"""Dishes, desired earnings and the average price (tasks 3.2 to 3.4)."""

from collections.abc import Callable
from decimal import Decimal
from uuid import uuid7

import pytest

from melio.kernel.errors import ConflictError, NotFoundError, ValidationFailedError
from melio.kernel.money import Money
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.menu import DesiredEarnings, Dish, DishUpdate
from tests.unit.test_brand import make
from tests.unit.test_brand_details import estimated, said


def euros(cents: int) -> Money:
    return Money(amount_minor=cents, currency="EUR")


def new_dish(name: str = "Gyro taco", cents: int | None = None) -> Dish:
    price = estimated(euros(cents)) if cents is not None else None
    return Dish(id=uuid7(), name=estimated(name), price=price)


def with_menu(*prices: int | None) -> Brand:
    brand = make()
    for number, cents in enumerate(prices):
        brand.add_dish(new_dish(f"Dish {number}", cents))
    return brand


# Dishes (3.2)


def test_a_dish() -> None:
    dish = Dish(
        id=uuid7(),
        name=said("  Gyro   taco "),
        description=estimated("Pork gyro in a corn tortilla"),
        main_ingredients=estimated(("pork", "corn tortilla", "Pork")),
        price=estimated(euros(1250)),
    )
    assert dish.name == said("Gyro taco")
    assert dish.main_ingredients is not None
    assert len(dish.main_ingredients.value) == 2
    assert dish.price_is_indicative
    assert dish.price_includes_vat


def test_a_menu_has_at_most_eight_dishes() -> None:
    brand = with_menu(*[1000] * 8)
    menu = brand.dishes
    with pytest.raises(ValidationFailedError) as error:
        brand.add_dish(new_dish("The ninth"))
    assert error.value.code == "menu_full"
    assert brand.dishes == menu


@pytest.mark.parametrize(("dishes", "missing"), [(0, 4), (3, 1), (4, 0), (8, 0)])
def test_fewer_than_four_are_allowed_but_some_are_missing(dishes: int, missing: int) -> None:
    assert with_menu(*[None] * dishes).missing_dishes == missing


@pytest.mark.parametrize("cents", [-1, 0, 20_001, 80_000])
def test_wrong_prices_are_rejected(cents: int) -> None:
    with pytest.raises(ValidationFailedError) as error:
        new_dish(cents=cents)
    assert (error.value.code, error.value.details) == ("amount_out_of_range", {"field": "price"})


def test_the_highest_price() -> None:
    assert new_dish(cents=20_000).price == estimated(euros(20_000))


def test_prices_are_in_euros() -> None:
    dollars = Money(amount_minor=1000, currency="USD")
    with pytest.raises(ValidationFailedError) as error:
        Dish(id=uuid7(), name=said("Taco"), price=said(dollars))
    assert error.value.code == "wrong_currency"


def test_changing_a_dish_keeps_the_rest_and_its_place() -> None:
    brand = with_menu(1000, 1100, 1200)
    first, second, third = brand.dishes
    assert brand.change_dish(second.id, DishUpdate(price=said(euros(1300))))
    assert brand.dishes == (first, brand.dish(second.id), third)
    assert brand.dish(second.id).name == second.name
    assert brand.dish(second.id).price == said(euros(1300))
    assert not brand.change_dish(second.id, DishUpdate(price=said(euros(1300))))
    with pytest.raises(ValidationFailedError):
        brand.change_dish(second.id, DishUpdate(price=said(euros(-1))))
    assert brand.dish(second.id).price == said(euros(1300))


def test_removing_a_dish_makes_room() -> None:
    brand = with_menu(*[1000] * 8)
    brand.remove_dish(brand.dishes[0].id)
    brand.add_dish(new_dish("Another"))
    assert [d.name.value for d in brand.dishes] == [*[f"Dish {n}" for n in range(1, 8)], "Another"]


def test_dish_names_do_not_repeat() -> None:
    brand = with_menu(1000, 1100)
    first, second = brand.dishes
    with pytest.raises(ValidationFailedError) as error:
        brand.add_dish(new_dish("DISH 0"))
    assert error.value.code == "dish_repeated"
    with pytest.raises(ValidationFailedError):
        brand.change_dish(second.id, DishUpdate(name=said("dish 0")))
    assert brand.change_dish(first.id, DishUpdate(name=said("DISH 0")))  # its own name


# Desired earnings (3.3)


def test_one_amount_for_the_menu_and_another_for_a_dish() -> None:
    brand = with_menu(1000, 1250)
    taco, bowl = brand.dishes
    assert brand.set_desired_earnings(DesiredEarnings(euros(150)))
    assert brand.set_dish_earnings(bowl.id, euros(200))
    bowl = brand.dish(bowl.id)
    assert (brand.earnings_for(taco), brand.earnings_for(bowl)) == (euros(150), euros(200))
    assert brand.earnings_percentage(taco) == Decimal("15.0")
    assert brand.earnings_percentage(bowl) == Decimal("16.0")

    # A new price keeps the amount and updates the percentage (FR-21).
    brand.change_dish(taco.id, DishUpdate(price=said(euros(900))))
    taco = brand.dish(taco.id)
    assert brand.earnings_for(taco) == euros(150)
    assert brand.earnings_percentage(taco) == Decimal("16.7")

    # A new amount for the menu does not touch the dish that has its own.
    brand.set_desired_earnings(DesiredEarnings(euros(180)))
    assert (brand.earnings_for(taco), brand.earnings_for(bowl)) == (euros(180), euros(200))
    brand.set_dish_earnings(bowl.id, None)
    assert brand.earnings_for(brand.dish(bowl.id)) == euros(180)


def test_not_asked_not_sure_and_an_amount_are_different() -> None:
    brand = with_menu(1000)
    [dish] = brand.dishes
    assert brand.desired_earnings is None  # not asked
    assert brand.set_desired_earnings(DesiredEarnings(None))
    assert brand.desired_earnings == DesiredEarnings(None)
    assert brand.desired_earnings.not_sure
    assert (brand.earnings_for(dish), brand.earnings_percentage(dish)) == (None, None)
    assert not brand.set_desired_earnings(DesiredEarnings(None))
    # Not sure about the menu, but clear about one dish
    brand.set_dish_earnings(dish.id, euros(200))
    assert brand.earnings_for(brand.dish(dish.id)) == euros(200)
    # Nothing is also an answer.
    brand.set_desired_earnings(DesiredEarnings(euros(0)))
    assert not brand.desired_earnings.not_sure


def test_no_percentage_without_a_price() -> None:
    brand = with_menu(None)
    brand.set_desired_earnings(DesiredEarnings(euros(150)))
    assert brand.earnings_for(brand.dishes[0]) == euros(150)
    assert brand.earnings_percentage(brand.dishes[0]) is None


def test_wrong_earnings_are_rejected() -> None:
    brand = with_menu(1000)
    with pytest.raises(ValidationFailedError):
        DesiredEarnings(euros(-1))
    with pytest.raises(ValidationFailedError):
        DesiredEarnings(euros(20_001))
    with pytest.raises(ValidationFailedError):
        brand.set_dish_earnings(brand.dishes[0].id, euros(-1))
    assert brand.dishes[0].own_earnings is None


# Average price (3.4)


@pytest.mark.parametrize(
    ("prices", "average"),
    [
        ((1000, 1100, 1250, 990), 1085),
        ((1000, None, 1200), 1100),  # only the dishes with a price
        ((1000, 1001), 1001),  # half a cent goes up
        ((1000, 1000, 1001), 1000),
    ],
)
def test_the_average_price(prices: tuple[int | None, ...], average: int) -> None:
    assert with_menu(*prices).average_dish_price == euros(average)


def test_no_average_without_prices() -> None:
    assert with_menu().average_dish_price is None
    assert with_menu(None, None).average_dish_price is None


def test_the_average_follows_the_current_prices() -> None:
    brand = with_menu(1000, 2000)
    brand.change_dish(brand.dishes[0].id, DishUpdate(price=said(euros(1200))))
    assert brand.average_dish_price == euros(1600)
    brand.remove_dish(brand.dishes[1].id)
    assert brand.average_dish_price == euros(1200)


# All of them


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b.add_dish(new_dish("New")),
        lambda b: b.change_dish(b.dishes[0].id, DishUpdate(name=said("New"))),
        lambda b: b.remove_dish(b.dishes[0].id),
        lambda b: b.set_desired_earnings(DesiredEarnings(None)),
        lambda b: b.set_dish_earnings(b.dishes[0].id, euros(100)),
    ],
)
def test_a_confirmed_menu_cannot_be_changed(change: Callable[[Brand], object]) -> None:
    brand = with_menu(1000)
    menu = brand.dishes
    brand.status = BrandStatus.CONFIRMED
    with pytest.raises(ConflictError):
        change(brand)
    assert (brand.dishes, brand.desired_earnings) == (menu, None)


def test_a_dish_that_is_not_in_the_menu() -> None:
    brand = with_menu(1000)
    for change in (
        lambda: brand.change_dish(uuid7(), DishUpdate()),
        lambda: brand.remove_dish(uuid7()),
        lambda: brand.set_dish_earnings(uuid7(), None),
    ):
        with pytest.raises(NotFoundError):
            change()


def test_a_dish_has_at_most_40_ingredients() -> None:
    def with_ingredients(count: int) -> Dish:
        names = tuple(f"ingredient {number}" for number in range(count))
        return Dish(id=uuid7(), name=said("Box"), main_ingredients=estimated(names))

    assert with_ingredients(40).main_ingredients is not None
    with pytest.raises(ValidationFailedError) as error:
        with_ingredients(41)
    assert error.value.code == "list_too_long"
