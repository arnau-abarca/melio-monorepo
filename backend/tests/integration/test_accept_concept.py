"""The creator accepts the written concept (task 5.6, C9)."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.kernel.clock import FixedClock
from melio.kernel.events import ActorType
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.partners.infrastructure.tables import CreatorRecord
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_brands import BRANDS, CONCEPT, act, get
from tests.integration.test_studio_conversations import HQ, new_creator

COMPLETE = {
    "name": "Opa Güey",
    "story": "Two grandmothers",
    "tone_of_voice": "Fun",
    "colors": [{"hex": "#FF6600", "name": "Orange"}],
    "typography": "Round letters",
    "positioning": "Fun and quick",
    "value_proposition": "Greek tacos at home",
    "add_dishes": [{"name": f"Dish {number}", "price": 10} for number in range(4)],
}


async def complete_brand(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    """The conversation of a brand that can be accepted."""
    conversation = await start(client, ana)
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT), ("save_brand_draft", COMPLETE),
    )  # fmt: skip
    return conversation


async def accept(
    client: httpx.AsyncClient, creator: dict[str, str], brand_id: str
) -> httpx.Response:
    return await client.post(f"{BRANDS}/{brand_id}/accept-concept", headers=creator)


async def acceptances(database: Database) -> list[EventRecord]:
    async with database.transaction() as session:
        query = select(EventRecord).where(EventRecord.type == "ConceptAccepted")
        return list(await session.scalars(query))


async def test_accepting_a_complete_concept(
    app: FastAPI, client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    ana = await new_creator(client)
    conversation = await complete_brand(app, client, ana)
    brand_id = conversation["brand"]["id"]
    before = await get(client, ana, brand_id)
    # Neither the logo nor the packaging idea, the earnings or the audience are needed.
    assert before["missing"]["to_accept"] == []
    assert before["missing"]["to_confirm"] != []
    assert before["concept_accepted_at"] is None

    later = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    app.state.clock = FixedClock(later)
    response = await accept(client, ana, brand_id)
    assert response.status_code == 200
    accepted = response.json()
    assert datetime.fromisoformat(accepted["concept_accepted_at"]) == later
    # Nothing else changes, so there is no new version.
    assert accepted == before | {
        "concept_accepted_at": accepted["concept_accepted_at"],
        "images": accepted["images"],
    }
    assert {image["status"] for image in accepted["images"]} == {"pending"}
    assert await get(client, ana, brand_id) == accepted
    hq = (await client.get(f"{HQ_BRANDS}/{brand_id}", headers=HQ)).json()
    assert hq["concept_accepted_at"] == accepted["concept_accepted_at"]

    [event] = await acceptances(database)
    assert (event.actor_type, str(event.record_id)) == (ActorType.CREATOR, brand_id)
    assert str(event.creator_id) == ana["X-Dev-Creator-Id"]
    assert event.details == {"version": before["version"]}
    async with database.transaction() as session:
        [creator] = await session.scalars(select(CreatorRecord))
        assert creator.last_activity_at == later


async def test_an_incomplete_concept_is_refused(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    conversation = await start(client, ana)
    without_name = {key: value for key, value in COMPLETE.items() if key != "name"}
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT), ("save_brand_draft", without_name),
    )  # fmt: skip
    response = await accept(client, ana, conversation["brand"]["id"])
    assert response.status_code == 409
    assert response.json() == {
        "code": "concept_incomplete",
        "message": "The written concept is not complete yet",
        "details": {"missing": [{"code": "name", "label": "Brand name"}]},
    }
    brand = await get(client, ana, conversation["brand"]["id"])
    assert brand["missing"]["to_accept"] == response.json()["details"]["missing"]
    assert brand["concept_accepted_at"] is None
    assert await acceptances(database) == []


async def test_accepting_again_changes_nothing(
    app: FastAPI, client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    ana = await new_creator(client)
    conversation = await complete_brand(app, client, ana)
    brand_id = conversation["brand"]["id"]
    first = (await accept(client, ana, brand_id)).json()
    app.state.clock = FixedClock(clock.now() + timedelta(days=1))
    # The brand can still change, even if something is missing again.
    await act(app, client, ana, conversation, ("save_brand_draft", {"remove_dishes": ["Dish 0"]}))
    again = await accept(client, ana, brand_id)
    assert again.status_code == 200
    assert again.json()["concept_accepted_at"] == first["concept_accepted_at"]
    assert again.json()["missing"]["to_accept"] != []
    assert len(await acceptances(database)) == 1


async def test_another_creators_brand(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    conversation = await complete_brand(app, client, ana)
    eve = await new_creator(client, "eve")
    response = await accept(client, eve, conversation["brand"]["id"])
    assert (response.status_code, response.json()["code"]) == (404, "brand_not_found")
    assert await acceptances(database) == []


@pytest.mark.parametrize("word", ["accept", "confirm", "approve"])
def test_the_agent_cannot_accept_it(word: str) -> None:
    actions = brand_builder_actions.definitions
    assert actions
    assert not [action.name for action in actions if word in action.name]
    # Nor through a field of another action.
    assert not [a.name for a in actions if word in str(a.input_schema.get("properties", {}).keys())]
