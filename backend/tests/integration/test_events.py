"""Events are saved with the change that caused them (task 1.14)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.database import Database
from melio.infra.events import EventBus, EventRecord
from melio.kernel.events import ActorType, DomainEvent


def make_event(event_type: str = "CreatorCreated") -> DomainEvent:
    creator_id = uuid7()
    return DomainEvent(
        type=event_type,
        record_type="creator",
        record_id=creator_id,
        creator_id=creator_id,
        actor_type=ActorType.HQ,
        actor_id="ana",
        occurred_at=datetime(2026, 12, 24, 9, 0, tzinfo=UTC),
        details={"source": "waiting list"},
    )


async def saved(database: Database) -> list[EventRecord]:
    async with database.transaction() as session:
        return list(await session.scalars(select(EventRecord).order_by(EventRecord.id)))


def follow_up(source: DomainEvent) -> EventRecord:
    """Stands for the change a subscriber makes in its own tables."""
    return EventRecord(
        type="FollowUp", record_type="sample", record_id=source.record_id,
        creator_id=source.creator_id, actor_type=ActorType.SYSTEM,
        occurred_at=source.occurred_at, details={},
    )  # fmt: skip


async def test_event_is_saved_with_every_field(database: Database) -> None:
    event = make_event()
    async with database.transaction() as session:
        await EventBus().publish(session, event)
    [record] = await saved(database)
    assert record.type == "CreatorCreated"
    assert record.record_type == "creator"
    assert record.record_id == record.creator_id == event.record_id
    assert record.actor_type is ActorType.HQ
    assert record.actor_id == "ana"
    assert record.occurred_at == event.occurred_at
    assert record.details == {"source": "waiting list"}


async def test_subscribers_run_in_the_same_transaction(database: Database) -> None:
    bus = EventBus()
    received: list[UUID] = []

    async def subscriber(session: AsyncSession, event: DomainEvent) -> None:
        received.append(event.record_id)
        session.add(follow_up(event))

    bus.subscribe("CreatorCreated", subscriber)
    event = make_event()
    async with database.transaction() as session:
        await bus.publish(session, event)
        await bus.publish(session, make_event("SomethingElse"))
    assert received == [event.record_id]
    assert {r.type for r in await saved(database)} == {
        "CreatorCreated",
        "FollowUp",
        "SomethingElse",
    }


async def test_change_and_event_disappear_together(database: Database) -> None:
    event = make_event()
    with pytest.raises(RuntimeError):
        async with database.transaction() as session:
            session.add(follow_up(event))  # the change
            await EventBus().publish(session, event)
            raise RuntimeError("later failure")
    assert await saved(database) == []


async def test_a_failing_subscriber_undoes_everything(database: Database) -> None:
    bus = EventBus()

    async def broken(session: AsyncSession, event: DomainEvent) -> None:
        raise RuntimeError("subscriber failed")

    bus.subscribe("CreatorCreated", broken)
    with pytest.raises(RuntimeError, match="subscriber failed"):
        async with database.transaction() as session:
            await bus.publish(session, make_event())
    assert await saved(database) == []
