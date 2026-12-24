"""Creators accept the current privacy notice (task 1.22)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid7

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.kernel.clock import FixedClock
from melio.kernel.events import ActorType

ACCEPT = "/v1/studio/profile/privacy-acceptance"
V1 = {"version": "v1"}


async def acceptances(database: Database) -> list[EventRecord]:
    async with database.transaction() as session:
        query = select(EventRecord).where(EventRecord.type == "PrivacyNoticeAccepted")
        return list(await session.scalars(query.order_by(EventRecord.occurred_at)))


async def test_accept_the_privacy_notice(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    clock = FixedClock(datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    app.state.clock = clock
    body = {"email": "ana@example.com", "social_account": {"platform": "x", "handle": "ana"}}
    created = await client.post("/v1/hq/creators", headers={"X-Dev-HQ-User": "marta"}, json=body)
    ana = {"X-Dev-Creator-Id": created.json()["id"]}

    clock.advance(timedelta(hours=1))
    response = await client.post(ACCEPT, headers=ana, json=V1)
    assert response.status_code == 200
    expected = {
        "current_version": "v1",
        "accepted": True,
        "accepted_version": "v1",
        "accepted_at": "2026-12-24T10:00:00Z",
    }
    assert response.json()["privacy_notice"] == expected
    profile = (await client.get("/v1/studio/profile", headers=ana)).json()
    assert profile["privacy_notice"] == expected

    [event] = await acceptances(database)
    assert str(event.record_id) == str(event.creator_id) == ana["X-Dev-Creator-Id"]
    assert event.actor_type is ActorType.CREATOR
    assert event.occurred_at == clock.now()
    assert event.details == {"version": "v1"}

    # Accepting again keeps the first date and adds no event.
    clock.advance(timedelta(hours=1))
    again = await client.post(ACCEPT, headers=ana, json=V1)
    assert again.json()["privacy_notice"] == expected
    assert len(await acceptances(database)) == 1

    # A new notice has to be accepted again.
    app.state.settings = app.state.settings.model_copy(update={"privacy_notice_version": "v2"})
    profile = (await client.get("/v1/studio/profile", headers=ana)).json()
    assert profile["privacy_notice"]["accepted"] is False
    # The page still showed v1, so nothing is accepted.
    outdated = await client.post(ACCEPT, headers=ana, json=V1)
    assert outdated.status_code == 409
    assert outdated.json()["code"] == "privacy_notice_outdated"
    assert outdated.json()["details"] == {"current_version": "v2"}
    profile = (await client.get("/v1/studio/profile", headers=ana)).json()
    assert profile["privacy_notice"]["accepted_version"] == "v1"
    assert len(await acceptances(database)) == 1

    accepted = await client.post(ACCEPT, headers=ana, json={"version": "v2"})
    assert accepted.json()["privacy_notice"]["accepted"] is True
    assert [e.details["version"] for e in await acceptances(database)] == ["v1", "v2"]


async def test_unknown_creator_cannot_accept(client: httpx.AsyncClient) -> None:
    response = await client.post(ACCEPT, headers={"X-Dev-Creator-Id": str(uuid7())}, json=V1)
    assert response.status_code == 404


async def test_the_version_is_required(client: httpx.AsyncClient) -> None:
    response = await client.post(ACCEPT, headers={"X-Dev-Creator-Id": str(uuid7())})
    assert response.status_code == 422
