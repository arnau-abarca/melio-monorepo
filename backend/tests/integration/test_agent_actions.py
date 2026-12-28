"""What the agent can do, and what it can never choose (task 2.11)."""

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any
from uuid import uuid7

import pytest
from sqlalchemy import select

from melio.infra.agent_actions import (
    ActionInput,
    ActionScope,
    AgentAction,
    ApprovalLevel,
    CreatorWords,
)
from melio.infra.context import Context
from melio.infra.events import EventRecord
from melio.kernel.errors import ConflictError
from melio.modules import brands
from melio.modules.ai import ActionCall, ActionResult
from melio.modules.ai.application.actions import ActionRegistry, brand_builder_actions
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.catalog import Cuisine, Equipment, FoodFormat
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.partners.domain.creator import Creator

WORDS = "Un griego-mexicano en Vic, con humor!"


@pytest.fixture
async def scope(ctx: Context, ana: Creator) -> ActionScope:
    brand = await brands.create_empty_brand(ctx, ana.id)
    return ActionScope(
        creator_id=ana.id,
        brand_id=brand.id,
        conversation_id=uuid7(),
        messages=(CreatorWords(uuid7(), WORDS),),
        creator_words=WORDS,
    )


async def run(ctx: Context, scope: ActionScope, **given: Any) -> tuple[ActionResult, Any]:
    call = ActionCall("call-1", "save_restaurant_concept", {"language": "ca", **given})
    result = await brand_builder_actions.run(ctx, scope, call)
    assert result.call_id == "call-1"
    return result, json.loads(result.content)


async def stored(ctx: Context, scope: ActionScope) -> Brand:
    ctx.session.expire_all()  # read it again from the database
    return await BrandRepository(ctx.session).get(scope.brand_id, creator_id=scope.creator_id)


def field_names(schema: Any) -> set[str]:
    """Every field at any depth."""
    if isinstance(schema, list):
        return set().union(*map(field_names, schema))
    if not isinstance(schema, dict):
        return set()
    return set(schema.get("properties", {})) | set().union(*map(field_names, schema.values()))


def test_the_agent_has_exactly_these_actions() -> None:
    names = [
        "save_restaurant_concept", "save_brand_draft", "set_desired_earnings", "save_recipe",
        "request_image",
    ]  # fmt: skip
    assert [a.name for a in brand_builder_actions.definitions] == names
    assert {a.approval for a in brands.AGENT_ACTIONS} == {ApprovalLevel.AUTO}


def test_no_action_accepts_a_brand_or_creator_from_the_model() -> None:
    for action in brand_builder_actions.definitions:
        names = field_names(action.input_schema)
        assert names  # the search works
        assert not [n for n in names if n.endswith("id") or "brand" in n or "creator" in n]
        assert action.input_schema["additionalProperties"] is False


def test_the_model_is_given_the_lists() -> None:
    concept, draft, *_ = brand_builder_actions.definitions
    lists = concept.input_schema["$defs"]
    assert lists["Cuisine"]["enum"] == [c.value for c in Cuisine]
    assert lists["FoodFormat"]["enum"] == [f.value for f in FoodFormat]
    assert draft.input_schema["$defs"]["Equipment"]["enum"] == [e.value for e in Equipment]


async def test_saves_the_concept_and_says_what_is_missing(ctx: Context, scope: ActionScope) -> None:
    result, content = await run(
        ctx, scope, main_cuisine="Greek", secondary_cuisine="Mexican", city="Vic"
    )
    assert not result.is_error
    assert content == {
        "saved": True,
        "version": 1,
        "concept": {
            "main_cuisine": "Greek",
            "secondary_cuisine": "Mexican",
            "food_format": None,
            "summary": None,
            "city": "Vic",
        },
        "still_missing": content["still_missing"],
    }
    missing = content["still_missing"]
    assert "main_cuisine" not in missing["written_concept"]
    assert {"food_format", "summary"} <= set(missing["written_concept"])
    assert "city" not in missing["confirmation"]
    brand = await stored(ctx, scope)
    assert brand.is_fusion
    assert brand.city is not None
    assert (brand.city.as_written, brand.market) == ("Vic", "other")
    assert brand.original_words == (WORDS,)  # exactly the creator's, not the model's
    event = (
        await ctx.session.scalars(
            select(EventRecord).where(EventRecord.type == "ConceptIdentified")
        )
    ).one()
    assert event.actor_type == "agent"


async def test_other_shows_its_description(ctx: Context, scope: ActionScope) -> None:
    _, content = await run(ctx, scope, main_cuisine="other", main_cuisine_description="Peruvian")
    assert content["concept"]["main_cuisine"] == "other: Peruvian"


@pytest.mark.parametrize(
    ("given", "code"),
    [
        ({"main_cuisine": "Martian"}, "invalid_input"),
        ({"main_cuisine": "Greek", "brand_id": str(uuid7())}, "invalid_input"),
        ({"main_cuisine": "Greek", "creator_id": str(uuid7())}, "invalid_input"),
        ({"main_cuisine": "Greek", "original_words": "made up"}, "invalid_input"),
        ({"main_cuisine": "Greek", "language": "fr"}, "invalid_input"),
        ({"main_cuisine": "other"}, "description_required"),
        ({"main_cuisine": "Greek", "secondary_cuisine": "Greek"}, "cuisine_repeated"),
        ({"city": "Vic"}, "concept_unknown"),
    ],
)
async def test_a_mistake_is_explained_and_saves_nothing(
    ctx: Context, scope: ActionScope, given: Mapping[str, Any], code: str
) -> None:
    before = await stored(ctx, scope)
    result, content = await run(ctx, scope, **given)
    assert result.is_error
    assert (content["saved"], content["code"]) == (False, code)
    assert await stored(ctx, scope) == before


async def test_a_wrong_value_shows_the_allowed_ones(ctx: Context, scope: ActionScope) -> None:
    _, content = await run(ctx, scope, main_cuisine="Martian")
    [problem] = content["details"]["fields"]
    assert problem["field"] == "main_cuisine"
    assert "Greek" in problem["problem"]


async def test_an_unknown_action(ctx: Context, scope: ActionScope) -> None:
    call = ActionCall("call-1", "confirm_brand", {})
    result = await brand_builder_actions.run(ctx, scope, call)
    assert result.is_error
    assert json.loads(result.content)["code"] == "unknown_action"


async def test_another_creators_brand_cannot_be_changed(ctx: Context, scope: ActionScope) -> None:
    result, content = await run(ctx, replace(scope, creator_id=uuid7()), main_cuisine="Greek")
    assert result.is_error
    assert content["code"] == "brand_not_found"


async def test_an_action_that_fails_halfway_is_undone(ctx: Context, scope: ActionScope) -> None:
    async def save_and_fail(ctx: Context, scope: ActionScope, _: ActionInput) -> dict[str, Any]:
        await brands.create_empty_brand(ctx, scope.creator_id)
        raise ConflictError("No")

    action = AgentAction(
        name="fails", description="", input_type=ActionInput, approval=ApprovalLevel.AUTO,
        run=save_and_fail,
    )  # fmt: skip
    result = await ActionRegistry([action]).run(ctx, scope, ActionCall("call-1", "fails", {}))
    assert result.is_error
    assert len(await BrandRepository(ctx.session).list_for_creator(scope.creator_id)) == 1


def test_the_agent_cannot_be_given_what_only_a_person_may_do() -> None:
    save = brands.AGENT_ACTIONS[0]
    with pytest.raises(ValueError, match="needs a person"):
        ActionRegistry([replace(save, approval=ApprovalLevel.REQUIRES_APPROVAL)])
    with pytest.raises(ValueError, match="two actions"):
        ActionRegistry([save, save])
