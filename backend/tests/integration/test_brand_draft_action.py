"""The agent fills in the brand (task 3.8)."""

import json
from collections.abc import Mapping
from typing import Any
from uuid import uuid7

import pytest

from melio.infra.agent_actions import ActionScope, CreatorWords
from melio.infra.context import Context
from melio.modules import brands
from melio.modules.ai import ActionCall, ActionResult
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Equipment
from melio.modules.brands.domain.details import Color, Complexity, ComplexityLevel
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.partners.domain.creator import Creator
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros

MENU = [{"name": f"Dish {number}", "price": 10 + number} for number in range(1, 5)]


@pytest.fixture
async def scope(ctx: Context, ana: Creator) -> ActionScope:
    brand = await brands.create_empty_brand(ctx, ana.id)
    return ActionScope(
        creator_id=ana.id,
        brand_id=brand.id,
        conversation_id=uuid7(),
        messages=(CreatorWords(uuid7(), "Tacos!"),),
        creator_words="Tacos!",
    )


async def run(
    ctx: Context, scope: ActionScope, action: str = "save_brand_draft", /, **given: Any
) -> tuple[ActionResult, Any]:
    # Through JSON, as the model sends it.
    call = ActionCall("call-1", action, json.loads(json.dumps(given)))
    result = await brand_builder_actions.run(ctx, scope, call)
    return result, json.loads(result.content)


async def stored(ctx: Context, scope: ActionScope) -> Brand:
    ctx.session.expire_all()  # read it again from the database
    return await BrandRepository(ctx.session).get(scope.brand_id, creator_id=scope.creator_id)


async def versions(ctx: Context, scope: ActionScope) -> list[BrandVersion]:
    return await BrandRepository(ctx.session).list_versions(
        scope.brand_id, creator_id=scope.creator_id
    )


async def test_every_part_can_be_saved(ctx: Context, scope: ActionScope) -> None:
    result, content = await run(
        ctx,
        scope,
        name="Opa Güey",
        story="One.\n\nTwo.",
        tone_of_voice="Cheeky",
        colors=[{"hex": "#ff6600", "name": "Orange"}, {"hex": "#000000"}],
        typography="Rounded",
        logo_idea="A taco with a moustache",
        packaging_idea="A sticker on a kraft box",
        target_customer="Students",
        positioning="Fun and quick",
        value_proposition="Two cuisines in one",
        equipment=[{"value": "fryer"}, {"value": "other", "description": "Smoker"}],
        techniques=["frying"],
        complexity={"level": "medium", "reason": "Two sauces"},
        stated=["name", "colors", "logo_idea"],
        add_dishes=[
            {
                "name": "Gyro taco",
                "description": "With tzatziki",
                "main_ingredients": ["pork", "yoghurt"],
                "price": 12.35,
                "stated": ["name"],
            }
        ],
    )
    assert not result.is_error
    assert (content["saved"], content["version"]) == (True, 1)
    brand = await stored(ctx, scope)
    assert brand.identity.name == said("Opa Güey")
    assert brand.identity.story == estimated("One.\n\nTwo.")
    assert brand.identity.tone_of_voice == estimated("Cheeky")
    assert brand.identity.colors == said((Color("#FF6600", "Orange"), Color("#000000")))
    assert brand.identity.typography == estimated("Rounded")
    assert brand.identity.logo_idea == said("A taco with a moustache")
    assert brand.identity.packaging_idea == estimated("A sticker on a kraft box")
    assert brand.strategy.target_customer == estimated("Students")
    assert brand.strategy.positioning == estimated("Fun and quick")
    assert brand.strategy.value_proposition == estimated("Two cuisines in one")
    assert brand.production.equipment == estimated(
        (Choice(Equipment.FRYER), Choice(Equipment.OTHER, "Smoker"))
    )
    assert brand.production.techniques == estimated(("frying",))
    assert brand.production.complexity == estimated(
        Complexity(ComplexityLevel.MEDIUM, "Two sauces")
    )
    [taco] = brand.dishes
    assert taco.name == said("Gyro taco")
    assert taco.description == estimated("With tzatziki")
    assert taco.main_ingredients == estimated(("pork", "yoghurt"))
    assert taco.price == estimated(euros(1235))


async def test_a_partial_update_keeps_the_rest(ctx: Context, scope: ActionScope) -> None:
    await run(ctx, scope, name="Opa", story="Two grandmothers.", add_dishes=MENU)
    before = await stored(ctx, scope)
    changes = [{"dish": " dish  2 ", "new_name": "Bowl", "price": 9.9, "stated": ["price"]}]
    _, content = await run(ctx, scope, name="Opa Güey", stated=["name"], change_dishes=changes)
    assert content["version"] == 2

    after = await stored(ctx, scope)
    assert after.identity.name == said("Opa Güey")
    assert after.identity.story == before.identity.story
    first, second, *others = after.dishes
    assert (first, *others) == (before.dishes[0], *before.dishes[2:])
    assert second.id == before.dishes[1].id
    assert (second.name, second.price) == (estimated("Bowl"), said(euros(990)))
    assert [version.brand for version in await versions(ctx, scope)] == [after, before]


async def test_a_ninth_dish_saves_nothing(ctx: Context, scope: ActionScope) -> None:
    eight = [{"name": f"Dish {number}"} for number in range(8)]
    await run(ctx, scope, add_dishes=eight)
    before = await stored(ctx, scope)
    result, content = await run(ctx, scope, name="Opa", add_dishes=[{"name": "The ninth"}])
    assert result.is_error
    assert (content["saved"], content["code"]) == (False, "menu_full")
    assert await stored(ctx, scope) == before
    assert len(await versions(ctx, scope)) == 1

    # With a full menu, a dish can still be swapped for another in one go.
    result, _ = await run(ctx, scope, remove_dishes=["DISH 0"], add_dishes=[{"name": "The ninth"}])
    assert not result.is_error
    names = [dish.name.value for dish in (await stored(ctx, scope)).dishes]
    assert names == [*[f"Dish {number}" for number in range(1, 8)], "The ninth"]


async def test_what_the_creator_said_stays_theirs(ctx: Context, scope: ActionScope) -> None:
    """The agent may send a value again without saying whose it is."""
    dish = {"name": "Taco", "price": 10, "stated": ["price"]}
    await run(ctx, scope, name="Opa", stated=["name"], add_dishes=[dish])
    _, content = await run(ctx, scope, name="Opa", change_dishes=[{"dish": "Taco", "price": 10}])
    assert content["version"] == 1  # nothing is new
    brand = await stored(ctx, scope)
    assert brand.identity.name == said("Opa")
    assert brand.dishes[0].price == said(euros(1000))

    # A different proposal is an estimate again.
    await run(ctx, scope, name="Opa Güey")
    assert (await stored(ctx, scope)).identity.name == estimated("Opa Güey")


@pytest.mark.parametrize(
    ("given", "code"),
    [
        ({"colors": [{"hex": "orange"}]}, "invalid_color"),
        ({"equipment": [{"value": "spaceship"}]}, "invalid_input"),
        ({"equipment": [{"value": "other"}]}, "description_required"),
        ({"complexity": {"level": "low"}}, "invalid_input"),
        ({"add_dishes": [{"name": "Taco", "price": 1250}]}, "amount_out_of_range"),  # in cents
        ({"add_dishes": [{"name": "Taco", "price": 12.505}]}, "invalid_input"),
        ({"add_dishes": [{"name": "dish 1"}]}, "dish_repeated"),
        ({"add_dishes": [{"name": "Taco", "id": "1"}]}, "invalid_input"),
        ({"change_dishes": [{"dish": "Pizza", "price": 9}]}, "dish_not_found"),
        ({"remove_dishes": ["Pizza"]}, "dish_not_found"),
        ({"stated": ["story"]}, "invalid_input"),  # not sent
        ({"main_cuisine": "Greek"}, "invalid_input"),  # it has its own action
    ],
)
async def test_a_mistake_saves_nothing(
    ctx: Context, scope: ActionScope, given: Mapping[str, Any], code: str
) -> None:
    await run(ctx, scope, add_dishes=MENU)
    before = await stored(ctx, scope)
    result, content = await run(ctx, scope, **{"name": "Opa", **given})
    assert result.is_error
    assert content["code"] == code
    assert await stored(ctx, scope) == before


async def test_an_unknown_dish_shows_the_menu(ctx: Context, scope: ActionScope) -> None:
    await run(ctx, scope, add_dishes=MENU[:2])
    _, content = await run(ctx, scope, remove_dishes=["Pizza"])
    assert content["details"] == {"dish": "Pizza", "menu": ["Dish 1", "Dish 2"]}


async def test_a_confirmed_brand_is_read_only(ctx: Context, scope: ActionScope) -> None:
    brand = await stored(ctx, scope)
    brand.status = BrandStatus.CONFIRMED
    await BrandRepository(ctx.session).save(brand)
    _, content = await run(ctx, scope, name="Opa")
    assert content["code"] == "brand_confirmed"


async def test_what_is_missing_shrinks_as_the_brand_is_filled_in(
    ctx: Context, scope: ActionScope
) -> None:
    """After every action, the agent is told what is left (task 3.10, FR-8)."""

    async def left(action: str, /, **given: Any) -> tuple[list[str], list[str]]:
        result, content = await run(ctx, scope, action, **given)
        assert not result.is_error
        missing = content["still_missing"]
        return list(missing["written_concept"]), list(missing["confirmation"])

    concept = {"main_cuisine": "Greek", "food_format": "bowls", "summary": "Greek bowls."}
    assert await left("save_restaurant_concept", language="en", **concept) == (
        ["name", "identity", "positioning", "value_proposition", "menu"],
        ["desired_earnings", "logo", "audience"],  # the city is in the profile
    )
    written, _ = await left("save_brand_draft", name="Opa", positioning="Quick")
    assert written == ["identity", "value_proposition", "menu"]
    written, confirmation = await left(
        "save_brand_draft",
        story="Two grandmothers.",
        tone_of_voice="Cheeky",
        colors=[{"hex": "#FF6600"}],
        typography="Rounded",
        value_proposition="Fresh",
        add_dishes=MENU,
    )
    assert (written, confirmation) == ([], ["desired_earnings", "logo", "audience"])
    assert await left("set_desired_earnings", not_sure=True) == ([], ["logo", "audience"])
