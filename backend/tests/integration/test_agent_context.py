"""What reaches the AI provider, and what never does (task 2.12, FR-4)."""

import json
import re
from typing import Any
from uuid import uuid7

import pytest

from melio.infra.context import Context
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.kernel.cities import City
from melio.kernel.events import ActorType
from melio.modules import brands
from melio.modules.ai import CreatorMessage, HistoryItem, SystemNote, TurnRequest
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.ai.application.agent_context import build_request, note_if_changed
from melio.modules.ai.domain.conversation import Conversation
from melio.modules.ai.prompts import load_instructions
from melio.modules.brands.domain.catalog import Choice, Equipment
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Identity,
    Production,
)
from melio.modules.brands.domain.menu import DesiredEarnings, Dish
from melio.modules.partners.application.profile import correct_profile
from melio.modules.partners.domain.creator import AudienceAnswer, Creator, FollowerRange
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros


@pytest.fixture
async def conversation(ctx: Context, ana: Creator) -> Conversation:
    brand = await brands.create_empty_brand(ctx, ana.id)
    return Conversation(
        id=uuid7(),
        creator_id=ana.id,
        brand_id=brand.id,
        is_internal_test=False,
        created_at=ctx.clock.now(),
    )


def known(note: SystemNote | None) -> Any:
    assert note is not None
    return json.loads(note.text.split("\n", 1)[1])


async def test_contact_details_never_reach_the_provider(
    ctx: Context, ana: Creator, conversation: Conversation
) -> None:
    history: list[HistoryItem] = [CreatorMessage("Vull fer un restaurant grec")]
    note = await note_if_changed(ctx, conversation, history)
    assert note is not None
    history.append(note)
    provider = FakeLlmProvider([PreparedReply(text="Bona idea!")])
    async for _ in provider.stream_turn(
        build_request(load_instructions(), brand_builder_actions, history)
    ):
        pass

    [request] = provider.requests
    sent = repr(request).casefold()
    assert "vull fer un restaurant grec" in sent  # the search works
    assert "barcelona" in sent
    assert ana.name is not None
    private = [
        ana.name, *ana.name.split(), ana.email, ana.social_account.handle,
        str(ana.id), ana.id.hex, str(conversation.brand_id), str(conversation.id),
    ]  # fmt: skip
    for value in private:
        assert not re.search(rf"\b{re.escape(value.casefold())}\b", sent), value


async def test_the_note_says_what_is_known_and_missing(
    ctx: Context, conversation: Conversation
) -> None:
    note = known(await note_if_changed(ctx, conversation, []))
    assert list(note["still_missing"]["written_concept"]) == [
        "main_cuisine", "food_format", "name", "identity", "positioning", "value_proposition",
        "menu", "summary",
    ]  # fmt: skip
    assert list(note["still_missing"]["confirmation"]) == ["desired_earnings", "logo", "audience"]
    assert note == {
        "creator_profile": {
            "city": "Barcelona",
            "follower_range": None,
            "main_audience_city": None,
            "main_audience_not_sure": False,
        },
        "still_missing": note["still_missing"],
        "restaurant_concept": {
            "main_cuisine": None,
            "secondary_cuisine": None,
            "food_format": None,
            "summary": None,
            "city": "Barcelona",
        },
        "brand": {},
        "menu": [],
        "recipes": [],
        "desired_earnings": "not asked",
        "concept_accepted": False,
        "brand_confirmed": False,
        "chosen_logo": "not chosen yet",
        "images": [],
    }


async def test_the_note_has_the_whole_brand(ctx: Context, conversation: Conversation) -> None:
    async def save(draft: brands.BrandDraft) -> brands.Brand:
        return await brands.save_brand_draft(
            ctx, conversation.brand_id, draft,
            creator_id=conversation.creator_id, actor=ActorType.AGENT,
        )  # fmt: skip

    smoker = Choice(Equipment.OTHER, "Smoker")
    taco = Dish(
        id=uuid7(),
        name=said("Gyro taco"),
        main_ingredients=estimated(("pork", "yoghurt")),
        price=estimated(euros(1250)),
    )
    await save(
        brands.BrandDraft(
            identity=Identity(
                name=said("Opa"), colors=estimated((Color("#FF6600", "Orange"), Color("#000000")))
            ),
            production=Production(
                equipment=estimated((Choice(Equipment.FRYER), smoker)),
                complexity=estimated(Complexity(ComplexityLevel.LOW, "Few steps")),
            ),
            add_dishes=(taco,),
        )
    )
    await brands.set_desired_earnings(
        ctx, conversation.brand_id, DesiredEarnings(euros(150)),
        creator_id=conversation.creator_id, actor=ActorType.AGENT,
    )  # fmt: skip
    note = known(await note_if_changed(ctx, conversation, []))
    assert note["brand"] == {
        "name": "Opa",
        "colors": ["#FF6600 Orange", "#000000"],
        "equipment": ["fryer", "other: Smoker"],
        "complexity": "low: Few steps",
        "your_estimates": ["colors", "equipment", "complexity"],
    }
    assert note["menu"] == [
        {
            "name": "Gyro taco",
            "main_ingredients": ["pork", "yoghurt"],
            "price": 12.5,
            "your_estimates": ["main_ingredients", "price"],
            "desired_earnings": 1.5,
            "percentage_of_price": 12.0,
        }
    ]
    assert note["desired_earnings"] == 1.5
    missing = note["still_missing"]
    assert missing["written_concept"]["identity"] == "Identity: story, tone of voice, typography"
    assert missing["written_concept"]["menu"] == "Menu: dishes to add: 3"
    assert str(taco.id) not in str(note)


async def test_the_audience_is_missing_until_both_answers_are_there(
    ctx: Context, conversation: Conversation
) -> None:
    async def missing() -> bool:
        note = known(await note_if_changed(ctx, conversation, []))
        return "audience" in note["still_missing"]["confirmation"]

    await correct_profile(
        ctx, conversation.creator_id, {"follower_range": FollowerRange.FROM_1K_TO_5K}
    )
    assert await missing()
    not_sure = AudienceAnswer(city=None)
    await correct_profile(ctx, conversation.creator_id, {"main_audience": not_sure})
    assert not await missing()


async def test_a_new_note_only_when_something_changed(
    ctx: Context, conversation: Conversation
) -> None:
    first = await note_if_changed(ctx, conversation, [])
    assert first is not None
    history: list[HistoryItem] = [CreatorMessage("Hola"), first, CreatorMessage("Grec")]
    assert await note_if_changed(ctx, conversation, history) is None

    await brands.save_restaurant_concept(
        ctx,
        conversation.brand_id,
        brands.ConceptInput(original_words="Grec", main_cuisine="Greek"),
        creator_id=conversation.creator_id,
        actor=ActorType.AGENT,
    )
    second = await note_if_changed(ctx, conversation, history)
    assert known(second)["restaurant_concept"]["main_cuisine"] == "Greek"
    assert second is not None
    history += [second, CreatorMessage("I ara?")]
    assert await note_if_changed(ctx, conversation, history) is None

    # The creator corrects their profile between two visits.
    await correct_profile(ctx, conversation.creator_id, {"city": City.from_text("Vic")})
    third = known(await note_if_changed(ctx, conversation, history))
    assert third["creator_profile"]["city"] == third["restaurant_concept"]["city"] == "Vic"


def test_the_request_has_the_instructions_the_actions_and_the_whole_history() -> None:
    history = (CreatorMessage("Hola"), SystemNote("..."))
    request = build_request(load_instructions(), brand_builder_actions, history)
    assert request == TurnRequest(
        instructions=load_instructions().text,
        history=history,
        actions=brand_builder_actions.definitions,
    )
