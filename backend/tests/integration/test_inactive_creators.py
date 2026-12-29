"""Creators are deleted 12 months after their last activity (task 7.5, FR-34)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from melio import worker
from melio.infra.context import Context, context_opener
from melio.infra.database import Database
from melio.kernel.clock import FixedClock
from melio.kernel.events import ActorType
from melio.modules.partners.application import deletion
from tests.integration.test_delete_creator import everything, with_data_everywhere
from tests.integration.test_studio_conversations import new_creator
from tests.integration.test_studio_profile import PROFILE


@pytest.fixture
def today(app: FastAPI) -> datetime:
    today = datetime(2027, 12, 25, 9, 0, tzinfo=UTC)
    app.state.clock = FixedClock(today)
    return today


async def last_active(
    app: FastAPI, client: httpx.AsyncClient, name: str, when: datetime
) -> dict[str, str]:
    now, app.state.clock = app.state.clock, FixedClock(when)
    creator: dict[str, str] = await new_creator(client, name)
    app.state.clock = now
    return creator


async def names(database: Database) -> list[str]:
    creators = (await everything(database))["partners_creators"]
    return sorted(creator["email"].split("@")[0] for creator in creators)


async def look(app: FastAPI) -> None:
    await deletion.delete_inactive_creators(context_opener(app.state))


async def test_after_12_months_without_activity(
    app: FastAPI, client: httpx.AsyncClient, database: Database, today: datetime
) -> None:
    for name, when in {
        "over": datetime(2026, 12, 24, 9, 0, tzinfo=UTC),  # 12 months and one day
        "exactly": datetime(2026, 12, 25, 9, 0, tzinfo=UTC),
        "almost": datetime(2026, 12, 25, 9, 1, tzinfo=UTC),
        "eleven": datetime(2027, 1, 25, 9, 0, tzinfo=UTC),
    }.items():
        await last_active(app, client, name, when)
    await look(app)
    assert await names(database) == ["almost", "eleven"]

    proofs = [e for e in (await everything(database))["events"] if e["type"] == "CreatorDeleted"]
    assert [(proof["actor_type"], proof["actor_id"], proof["occurred_at"]) for proof in proofs] == [
        (ActorType.SYSTEM, None, today)
    ] * 2


async def test_all_their_data_goes(
    app: FastAPI, client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    """The same deletion as at their request (7.1)."""
    await with_data_everywhere(app, client, "ana")
    app.state.clock = FixedClock(clock.now() + timedelta(days=366))
    await look(app)
    left = await everything(database)
    assert {name for name, rows in left.items() if rows} == {"events", "files_pending_removals"}
    assert [event["type"] for event in left["events"]] == ["CreatorDeleted"]


async def test_doing_something_starts_again(
    app: FastAPI, client: httpx.AsyncClient, database: Database, today: datetime
) -> None:
    ana = await last_active(app, client, "ana", today - timedelta(days=364))
    assert (await client.patch(PROFILE, headers=ana, json={"city": "Vic"})).is_success
    app.state.clock = FixedClock(today + timedelta(days=300))
    await look(app)
    assert await names(database) == ["ana"]


async def test_29_february(app: FastAPI, client: httpx.AsyncClient, database: Database) -> None:
    app.state.clock = FixedClock(datetime(2028, 2, 29, 9, 0, tzinfo=UTC))
    await last_active(app, client, "over", datetime(2027, 2, 28, 9, 0, tzinfo=UTC))
    await last_active(app, client, "not_yet", datetime(2027, 3, 1, 9, 0, tzinfo=UTC))
    await look(app)
    assert await names(database) == ["not_yet"]


async def test_one_problem_does_not_keep_the_others(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    today: datetime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old = today - timedelta(days=500)
    first = await last_active(app, client, "first", old)
    await last_active(app, client, "second", old)
    delete = deletion.delete_creator

    async def fails_for_first(ctx: Context, creator_id: UUID, **who: Any) -> deletion.Deletion:
        done = await delete(ctx, creator_id, **who)
        if str(creator_id) == first["X-Dev-Creator-Id"]:
            raise OSError("Something broke")
        return done

    with monkeypatch.context() as broken:
        broken.setattr(deletion, "delete_creator", fails_for_first)
        await look(app)
    assert await names(database) == ["first"]
    await look(app)  # the next day
    assert await names(database) == []


async def test_somebody_who_comes_back_at_that_moment(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    today: datetime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After looking who is inactive, and before deleting them."""
    ana = await last_active(app, client, "ana", today - timedelta(days=500))
    open_context, times = context_opener(app.state), 0

    @asynccontextmanager
    async def ana_gets_in_between() -> AsyncIterator[Context]:
        nonlocal times
        times += 1
        if times == 2:
            assert (await client.patch(PROFILE, headers=ana, json={"city": "Vic"})).is_success
        async with open_context() as ctx:
            yield ctx

    await deletion.delete_inactive_creators(ana_gets_in_between)
    assert times == 2
    assert await names(database) == ["ana"]


async def test_the_worker_looks_when_it_starts_and_every_day(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    today: datetime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def until(*left: str) -> None:
        async with asyncio.timeout(5):
            while await names(database) != sorted(left):  # noqa: ASYNC110 - no event for this
                await asyncio.sleep(0.02)

    look_for_them, looks = deletion.delete_inactive_creators, 0

    async def busy_first(open_context: Any) -> None:
        nonlocal looks
        looks += 1
        if looks == 1:
            raise OSError("database is locked")
        await look_for_them(open_context)

    monkeypatch.setattr(deletion, "delete_inactive_creators", busy_first)
    monkeypatch.setattr(worker, "DAILY_RETRY", 0.01)
    monkeypatch.setattr(worker, "DAY", 0.05)
    await last_active(app, client, "ana", today - timedelta(days=500))
    await last_active(app, client, "eva", today - timedelta(days=100))
    await app.state.worker.start()
    try:
        await until("eva")
        app.state.clock = FixedClock(today + timedelta(days=300))
        await until()
    finally:
        await app.state.worker.close()
