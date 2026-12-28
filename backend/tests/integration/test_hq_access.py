"""What HQ opens and exports is recorded (tasks 6.8 and 6.9)."""

from typing import Any
from uuid import UUID, uuid7

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.kernel.clock import FixedClock
from melio.kernel.events import ActorType
from tests.integration.test_hq_brands import BRANDS, start
from tests.integration.test_hq_creator_brands import CREATORS
from tests.integration.test_hq_export import EXPORT, whole_brand
from tests.integration.test_studio_conversations import HQ, new_creator

PAU = {"X-Dev-HQ-User": "pau"}


async def recorded(database: Database, *types: str) -> list[EventRecord]:
    """What HQ has done, except creating creators."""
    async with database.transaction() as session:
        query = select(EventRecord).where(EventRecord.actor_type == ActorType.HQ)
        query = query.where(EventRecord.type != "CreatorCreated").order_by(EventRecord.id)
        return [event for event in await session.scalars(query) if not types or event.type in types]


async def test_every_brand_view(
    client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    ana = await new_creator(client)
    brand_id = (await start(client, ana))["brand"]["id"]
    for user in (HQ, PAU):
        assert (await client.get(f"{BRANDS}/{brand_id}", headers=user)).status_code == 200
    events = await recorded(database)
    assert [(event.type, event.actor_id) for event in events] == [
        ("BrandViewed", "marta"), ("BrandViewed", "pau"),
    ]  # fmt: skip
    event = events[0]
    assert (event.record_type, event.record_id) == ("brand", UUID(brand_id))
    # So it is deleted with the rest of the creator's data.
    assert event.creator_id == UUID(ana["X-Dev-Creator-Id"])
    assert event.occurred_at == clock.now()


async def test_every_brand_export_with_its_filters(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    await whole_brand(app, client, ana)
    await start(client, ana)
    filters: dict[str, Any] = {
        "city": "bcn", "equipment": ["fryer", "wok"], "created_from": "2020-01-01",
        "average_price_from": 0,
    }  # fmt: skip
    asked = ({}, {"level": "dish", **filters}, {"cuisine": "Thai"})
    for params in asked:
        response = await client.get(EXPORT, headers=PAU, params=params)
        assert response.status_code == 200
    events = await recorded(database)
    assert {(e.type, e.record_type, e.actor_id, e.creator_id) for e in events} == {
        ("BrandsExported", "export", "pau", None)
    }
    assert len({event.record_id for event in events}) == 3
    assert [event.details for event in events] == [
        {"level": "brand", "filters": {}, "brands": 2},
        {"level": "dish", "filters": filters, "brands": 1},
        {"level": "brand", "filters": {"cuisine": "Thai"}, "brands": 0},
    ]


async def test_every_creator_export(client: httpx.AsyncClient, database: Database) -> None:
    for name in ("ana", "eva"):
        await new_creator(client, name)
    assert (await client.get(f"{CREATORS}/export", headers=PAU)).status_code == 200
    [event] = await recorded(database)
    assert (event.type, event.actor_id, event.creator_id) == ("CreatorDataExported", "pau", None)
    assert event.details == {"creators": 2}  # nobody's name or email


async def test_nothing_is_recorded_when_nothing_is_shown(
    client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    brand_id = (await start(client, ana))["brand"]["id"]
    assert (await client.get(f"{BRANDS}/{uuid7()}", headers=HQ)).status_code == 404
    assert (await client.get(f"{BRANDS}/{brand_id}", headers=ana)).status_code == 401
    assert (await client.get(EXPORT, headers=HQ, params={"level": "x"})).status_code == 422
    assert (await client.get(BRANDS, headers=HQ)).status_code == 200  # only the list
    assert await recorded(database) == []
