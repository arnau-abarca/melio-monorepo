"""The creator confirms the brand (task 6.1, FR-27 and FR-28)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.integrations.llm.fake import PreparedReply
from melio.kernel.clock import FixedClock
from melio.kernel.events import ActorType
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.partners.infrastructure.tables import CreatorRecord
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_choose_logo import choose, upload
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_brands import BRANDS, act, get
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.integration.test_studio_profile import PROFILE
from tests.integration.test_turns import CONVERSATIONS, finished, leave_after_the_first_piece

ANSWERS = {"follower_range": "10k_to_50k", "main_audience": {"not_sure": True}}


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


async def ready_to_confirm(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], answers: Any = ANSWERS
) -> Any:
    """The conversation of a brand with nothing missing, with the creator's own logo."""
    conversation = await complete_brand(app, client, ana)
    await act(app, client, ana, conversation, ("set_desired_earnings", {"not_sure": True}))
    logo = await upload(client, ana, conversation)
    assert (await choose(client, ana, conversation, logo)).status_code == 200
    assert (await accept(client, ana, conversation["brand"]["id"])).status_code == 200
    assert (await client.patch(PROFILE, headers=ana, json=answers)).status_code == 200
    return conversation


async def confirm(
    client: httpx.AsyncClient, creator: dict[str, str], brand_id: str
) -> httpx.Response:
    return await client.post(f"{BRANDS}/{brand_id}/confirm", headers=creator)


async def confirmations(database: Database) -> list[EventRecord]:
    async with database.transaction() as session:
        query = select(EventRecord).where(EventRecord.type == "BrandConfirmed")
        return list(await session.scalars(query))


async def test_confirming_a_complete_brand(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    conversation = await ready_to_confirm(app, client, ana)
    brand_id = conversation["brand"]["id"]
    before = await get(client, ana, brand_id)
    assert (before["status"], before["missing"]["to_confirm"]) == ("draft", [])

    later = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
    app.state.clock = FixedClock(later)
    response = await confirm(client, ana, brand_id)
    assert response.status_code == 200
    confirmed = response.json()
    assert confirmed == before | {"status": "confirmed", "version": before["version"] + 1}
    assert await get(client, ana, brand_id) == confirmed
    hq = (await client.get(f"{HQ_BRANDS}/{brand_id}", headers=HQ)).json()
    assert hq["status"] == "confirmed"

    last, previous, *_ = (await get(client, ana, f"{brand_id}/versions"))["items"]
    assert (last["number"], last["changed_by"]) == (confirmed["version"], "creator")
    assert (last["brand"]["status"], previous["brand"]["status"]) == ("confirmed", "draft")

    [event] = await confirmations(database)
    assert (event.actor_type, str(event.record_id)) == (ActorType.CREATOR, brand_id)
    assert str(event.creator_id) == ana["X-Dev-Creator-Id"]
    assert (event.occurred_at, event.details) == (later, {"version": confirmed["version"]})
    async with database.transaction() as session:
        [creator] = await session.scalars(select(CreatorRecord))
        assert creator.last_activity_at == later


async def test_a_brand_without_a_logo_or_answers_is_refused(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]
    before = await get(client, ana, brand_id)
    response = await confirm(client, ana, brand_id)
    assert response.status_code == 409
    assert response.json() == {
        "code": "brand_incomplete",
        "message": "The brand is not complete yet",
        "details": {
            "missing": [
                {
                    "code": "desired_earnings",
                    "label": 'Desired earnings per dish sold, or "not sure"',
                },
                {"code": "logo", "label": "Logo"},
                {
                    "code": "audience",
                    "label": 'Follower range and main audience city, or "not sure"',
                },
            ]
        },
    }
    assert before["missing"]["to_confirm"] == response.json()["details"]["missing"]
    assert await get(client, ana, brand_id) == before
    assert await confirmations(database) == []


async def test_a_new_brand_is_refused_with_the_whole_list(
    client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    response = await confirm(client, ana, (await start(client, ana))["brand"]["id"])
    assert response.status_code == 409
    # The city comes from the profile.
    assert [item["code"] for item in response.json()["details"]["missing"]] == [
        "main_cuisine", "food_format", "name", "identity", "positioning", "value_proposition",
        "menu", "desired_earnings", "logo", "audience",
    ]  # fmt: skip


@pytest.mark.parametrize("answered", list(ANSWERS))
async def test_both_audience_answers_are_needed(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], answered: str
) -> None:
    only_one = {answered: ANSWERS[answered]}
    conversation = await ready_to_confirm(app, client, ana, only_one)
    response = await confirm(client, ana, conversation["brand"]["id"])
    assert response.status_code == 409
    assert [item["code"] for item in response.json()["details"]["missing"]] == ["audience"]


async def test_confirming_again_changes_nothing(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    clock: FixedClock,
    ana: dict[str, str],
) -> None:
    brand_id = (await ready_to_confirm(app, client, ana))["brand"]["id"]
    first = (await confirm(client, ana, brand_id)).json()
    app.state.clock = FixedClock(clock.now() + timedelta(days=1))
    again = await confirm(client, ana, brand_id)
    assert (again.status_code, again.json()) == (200, first)
    assert len(await confirmations(database)) == 1


async def test_it_waits_for_the_reply_in_progress(
    app: FastAPI, live: httpx.AsyncClient, database: Database, gate: asyncio.Event
) -> None:
    gate.set()
    ana = await new_creator(live)
    conversation = await ready_to_confirm(app, live, ana)
    brand_id, url = conversation["brand"]["id"], f"{CONVERSATIONS}/{conversation['id']}"

    gate.clear()
    rename = ("save_brand_draft", {"name": "The new name"})
    app.state.llm.prepare(
        PreparedReply(text="One moment.", actions=(rename,)), PreparedReply(text="Done!")
    )
    await leave_after_the_first_piece(live, url, ana, "Change the name")
    refused = await confirm(live, ana, brand_id)
    assert (refused.status_code, refused.json()["code"]) == (409, "reply_in_progress")
    # Another creator does not learn that it exists.
    assert (await confirm(live, await new_creator(live, "eve"), brand_id)).status_code == 404
    assert await confirmations(database) == []

    gate.set()
    await finished(live, url, ana)
    confirmed = (await confirm(live, ana, brand_id)).json()
    assert (confirmed["status"], confirmed["identity"]["name"]) == (
        "confirmed",
        "The new name",
    )

    # Once confirmed, a reply can no longer change it, so confirming again is harmless.
    gate.clear()
    app.state.llm.prepare(PreparedReply(text="You are welcome"))
    await leave_after_the_first_piece(live, url, ana, "Thanks")
    assert (await confirm(live, ana, brand_id)).json() == confirmed
    gate.set()
    await finished(live, url, ana)


async def test_another_creators_brand(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    brand_id = (await ready_to_confirm(app, client, ana))["brand"]["id"]
    response = await confirm(client, await new_creator(client, "eve"), brand_id)
    assert (response.status_code, response.json()["code"]) == (404, "brand_not_found")
    assert (await get(client, ana, brand_id))["status"] == "draft"
    assert await confirmations(database) == []


def test_the_agent_cannot_confirm_it() -> None:
    assert {action.name for action in brand_builder_actions.definitions} == {
        "save_restaurant_concept", "save_brand_draft", "set_desired_earnings",
        "save_recipe", "request_image",
    }  # fmt: skip
    for action in brand_builder_actions.definitions:
        fields = action.input_schema.get("properties", {})
        assert not [f for f in fields if "confirm" in f or "status" in f]
