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
from melio.modules.partners.application.profile import correct_profile
from melio.modules.partners.domain.creator import Creator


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
    assert known(await note_if_changed(ctx, conversation, [])) == {
        "creator_profile": {
            "city": "Barcelona",
            "follower_range": None,
            "main_audience_city": None,
            "main_audience_not_sure": False,
        },
        "still_missing": ["main_cuisine", "food_format", "summary"],
        "restaurant_concept": {
            "main_cuisine": None,
            "secondary_cuisine": None,
            "food_format": None,
            "summary": None,
            "city": "Barcelona",
        },
    }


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
