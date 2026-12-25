"""The agent records what the creator would like to earn (task 3.9, FR-20 to FR-22)."""

from collections.abc import Mapping
from typing import Any

import pytest

from melio.infra.agent_actions import ActionScope
from melio.infra.context import Context
from melio.modules.brands.domain.menu import DesiredEarnings
from tests.integration.test_brand_draft_action import run, scope, stored, versions
from tests.unit.test_menu import euros

__all__ = ["scope"]  # the fixture

EARNINGS = "set_desired_earnings"
MENU = [{"name": "Taco", "price": 10}, {"name": "Bowl", "price": 12.5}, {"name": "Fries"}]


async def test_an_amount_for_the_menu_and_another_for_a_dish(
    ctx: Context, scope: ActionScope
) -> None:
    _, content = await run(ctx, scope, add_dishes=MENU)
    assert content["desired_earnings"]["menu"] == "not asked"

    await run(ctx, scope, EARNINGS, amount=1.5)
    result, content = await run(ctx, scope, EARNINGS, amount=2, dish="bowl")
    assert not result.is_error
    assert content == content | {
        "saved": True,
        "version": 3,
        "desired_earnings": {
            "menu": 1.5,
            "dishes": [
                {"dish": "Taco", "price": 10, "desired_earnings": 1.5, "percentage_of_price": 15},
                {
                    "dish": "Bowl",
                    "price": 12.5,
                    "desired_earnings": 2,
                    "percentage_of_price": 16,
                    "has_its_own_amount": True,
                },
                {"dish": "Fries", "desired_earnings": 1.5},
            ],
        },
    }
    brand = await stored(ctx, scope)
    assert brand.desired_earnings == DesiredEarnings(euros(150))
    assert [dish.own_earnings for dish in brand.dishes] == [None, euros(200), None]
    assert (await versions(ctx, scope))[0].brand == brand

    # A new price keeps the amount, and the agent sees the new percentage (FR-21).
    _, content = await run(ctx, scope, change_dishes=[{"dish": "Taco", "price": 12}])
    taco = content["desired_earnings"]["dishes"][0]
    assert (taco["desired_earnings"], taco["percentage_of_price"]) == (1.5, 12.5)

    # A new amount for the menu does not touch the dish with its own.
    await run(ctx, scope, EARNINGS, amount=1)
    brand = await stored(ctx, scope)
    assert [brand.earnings_for(dish) for dish in brand.dishes] == [
        euros(100), euros(200), euros(100),
    ]  # fmt: skip


async def test_not_sure(ctx: Context, scope: ActionScope) -> None:
    await run(ctx, scope, add_dishes=MENU)
    _, content = await run(ctx, scope, EARNINGS, not_sure=True)
    assert content["desired_earnings"]["menu"] == "not sure"
    assert (await stored(ctx, scope)).desired_earnings == DesiredEarnings(None)


async def test_not_sure_about_a_dish_goes_back_to_the_menu(
    ctx: Context, scope: ActionScope
) -> None:
    await run(ctx, scope, add_dishes=MENU)
    await run(ctx, scope, EARNINGS, amount=1.5)
    await run(ctx, scope, EARNINGS, amount=2, dish="Taco")
    await run(ctx, scope, EARNINGS, not_sure=True, dish="Taco")
    brand = await stored(ctx, scope)
    assert brand.desired_earnings == DesiredEarnings(euros(150))
    assert brand.dishes[0].own_earnings is None
    assert brand.earnings_for(brand.dishes[0]) == euros(150)


async def test_nothing_is_an_answer(ctx: Context, scope: ActionScope) -> None:
    _, content = await run(ctx, scope, EARNINGS, amount=0)
    assert content["desired_earnings"]["menu"] == 0
    assert (await stored(ctx, scope)).desired_earnings == DesiredEarnings(euros(0))


@pytest.mark.parametrize(
    ("given", "code"),
    [
        ({}, "invalid_input"),
        ({"amount": 1, "not_sure": True}, "invalid_input"),
        ({"amount": 1.505}, "invalid_input"),
        ({"amount": -1}, "amount_out_of_range"),
        ({"amount": 201}, "amount_out_of_range"),
        ({"amount": 1, "dish": "Pizza"}, "dish_not_found"),
    ],
)
async def test_a_mistake_saves_nothing(
    ctx: Context, scope: ActionScope, given: Mapping[str, Any], code: str
) -> None:
    await run(ctx, scope, add_dishes=MENU)
    before = await stored(ctx, scope)
    result, content = await run(ctx, scope, EARNINGS, **given)
    assert result.is_error
    assert content["code"] == code
    assert await stored(ctx, scope) == before
