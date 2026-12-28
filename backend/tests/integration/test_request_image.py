"""The agent asks for another image (task 5.11, FR-24)."""

import json
from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.agent_actions import ActionScope, CreatorWords
from melio.infra.context import context_opener
from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.modules.ai import ActionCall
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.ai.domain import images as rules
from melio.modules.ai.domain.images import ImageKind, ImageStatus
from melio.modules.brands.infrastructure.tables import BrandRecord
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_first_images import jobs_of
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator

LOGOS = {"kind": "logo", "how_many": 3}


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    """Not accepted yet."""
    return await complete_brand(app, client, ana)


async def ask(
    app: FastAPI, ana: dict[str, str], conversation: Any, given: dict[str, Any]
) -> dict[str, Any]:
    """What the agent is told."""
    scope = ActionScope(
        creator_id=UUID(ana["X-Dev-Creator-Id"]),
        brand_id=UUID(conversation["brand"]["id"]),
        conversation_id=UUID(conversation["id"]),
        messages=(CreatorWords(uuid7(), "Another logo"),),
        creator_words="Another logo",
    )
    async with context_opener(app.state)() as ctx:
        call = ActionCall("call-1", "request_image", given)
        told = await brand_builder_actions.run(ctx, scope, call)
    content: dict[str, Any] = json.loads(told.content)
    assert told.is_error is ("code" in content)
    return content


async def edit(database: Database, conversation: Any, **values: Any) -> None:
    async with database.transaction() as session:
        record = await session.get(BrandRecord, UUID(conversation["brand"]["id"]))
        assert record is not None
        for name, value in values.items():
            setattr(record, name, value)


async def test_only_after_the_concept_is_accepted(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    told = await ask(app, ana, conversation, {"kind": "logo"})
    assert told["code"] == "concept_not_accepted"
    assert await jobs_of(database, brand_id) == []

    await accept(client, ana, brand_id)
    first = await jobs_of(database, brand_id)
    told = await ask(app, ana, conversation, {"kind": "logo"})
    assert told == {
        "requested": 1,
        "status": "being made, not ready yet",
        "images_left": 40 - len(first) - 1,
    }
    *before, new = await jobs_of(database, brand_id)
    assert before == first
    assert (new.kind, new.status) == (ImageKind.LOGO, ImageStatus.PENDING)


async def test_alternatives_to_the_creators_own_logo(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    """In a real turn: the creator writes, the agent asks, and the worker makes them."""
    brand_id = conversation["brand"]["id"]
    await edit(database, conversation, logo_file_id=uuid7())  # choosing one comes in 5.12
    await accept(client, ana, brand_id)
    assert ImageKind.LOGO not in [job.kind for job in await jobs_of(database, brand_id)]

    changed = ("save_brand_draft", {"logo_idea": "A dancing olive"})
    await act(app, client, ana, conversation, changed, ("request_image", LOGOS))
    await make(app)
    logos = [job for job in await jobs_of(database, brand_id) if job.kind is ImageKind.LOGO]
    assert [job.status for job in logos] == [ImageStatus.SUCCEEDED] * 3
    images: FakeImageGenerator = app.state.images
    asked = [r.prompt for r in images.requests if r.transparent_background]
    assert len(set(asked)) == 3  # three different options
    assert all("A dancing olive" in prompt for prompt in asked)


async def test_the_brand_is_not_announced_as_changed(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    await accept(client, ana, conversation["brand"]["id"])
    llm: FakeLlmProvider = app.state.llm
    llm.prepare(PreparedReply(actions=(("request_image", LOGOS),)), PreparedReply(text="Done!"))
    url = f"{CONVERSATIONS}/{conversation['id']}/messages"
    reply = await client.post(url, headers=ana, json={"text": "More logos"})
    assert "event: done" in reply.text
    assert "concept_saved" not in reply.text


async def test_a_dish_and_the_packaging(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    await accept(client, ana, brand_id)
    first = await jobs_of(database, brand_id)
    told = await ask(app, ana, conversation, {"kind": "dish", "dish": "Pizza"})
    assert told["code"] == "dish_not_found"
    assert "Dish 1" in told["details"]["menu"]
    told = await ask(app, ana, conversation, {"kind": "packaging"})
    assert told["code"] == "packaging_idea_missing"
    assert await jobs_of(database, brand_id) == first

    await act(app, client, ana, conversation, ("save_brand_draft", {"packaging_idea": "A box"}))
    assert (await ask(app, ana, conversation, {"kind": "packaging"}))["requested"] == 1
    assert (await ask(app, ana, conversation, {"kind": "dish", "dish": "dish 1"}))["requested"] == 1
    packaging, dish = (await jobs_of(database, brand_id))[-2:]
    assert packaging.kind is ImageKind.PACKAGING
    assert dish.dish_id == [job.dish_id for job in first if job.dish_id][1]


@pytest.mark.parametrize(
    "given",
    [
        {"kind": "dish"},
        {"kind": "logo", "dish": "Dish 1"},
        {"kind": "main", "how_many": 2},
        {"kind": "logo", "how_many": 4},
        {"kind": "logo", "how_many": 0},
        {"kind": "video"},
    ],
)
async def test_a_wrong_request_is_explained(
    app: FastAPI, ana: dict[str, str], conversation: Any, given: dict[str, Any]
) -> None:
    assert (await ask(app, ana, conversation, given))["code"] == "invalid_input"


async def test_it_counts_towards_the_limit(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brand_id = conversation["brand"]["id"]
    await accept(client, ana, brand_id)
    first = await jobs_of(database, brand_id)
    monkeypatch.setattr(rules, "MAX_IMAGES", len(first) + 2)
    told = await ask(app, ana, conversation, LOGOS)
    assert (told["code"], told["details"]["left"]) == ("too_many_images", 2)
    assert await jobs_of(database, brand_id) == first
    assert (await ask(app, ana, conversation, LOGOS | {"how_many": 2}))["requested"] == 2


async def test_not_for_a_confirmed_brand(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    await accept(client, ana, conversation["brand"]["id"])
    await edit(database, conversation, status="confirmed")  # confirming comes in 6.1
    assert (await ask(app, ana, conversation, LOGOS))["code"] == "brand_confirmed"
