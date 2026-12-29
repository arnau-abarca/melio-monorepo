"""Event records and in-process subscribers (tasks 1.14, 6.9, 6.11 and 7.1).

An event is saved in the same transaction as the change that caused it, and its
subscribers run in that transaction too. If anything fails, everything is undone.
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Enum, String, delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from melio.infra.database import Base, RecordMixin, UtcDateTime
from melio.kernel.events import ActorType, DomainEvent


class EventRecord(RecordMixin, Base):
    __tablename__ = "events"  # shared by all modules, so it has no module prefix

    type: Mapped[str] = mapped_column(String(100), index=True)
    record_type: Mapped[str] = mapped_column(String(50))
    record_id: Mapped[UUID] = mapped_column(index=True)
    creator_id: Mapped[UUID | None] = mapped_column(index=True)
    actor_type: Mapped[ActorType] = mapped_column(
        Enum(
            ActorType, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e]
        )
    )
    actor_id: Mapped[str | None] = mapped_column(String(100))
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime)
    details: Mapped[dict[str, Any]] = mapped_column(JSON)


type Subscriber = Callable[[AsyncSession, DomainEvent], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: defaultdict[str, list[Subscriber]] = defaultdict(list)

    def subscribe(self, event_type: str, subscriber: Subscriber) -> None:
        self._subscribers[event_type].append(subscriber)

    async def publish(self, session: AsyncSession, event: DomainEvent) -> None:
        session.add(
            EventRecord(
                type=event.type,
                record_type=event.record_type,
                record_id=event.record_id,
                creator_id=event.creator_id,
                actor_type=event.actor_type,
                actor_id=event.actor_id,
                occurred_at=event.occurred_at,
                details=dict(event.details),
            )
        )
        await session.flush()
        for subscriber in self._subscribers[event.type]:
            await subscriber(session, event)


async def events_about(session: AsyncSession, record_ids: Iterable[UUID]) -> list[EventRecord]:
    """What has happened to these records, oldest first."""
    query = (
        select(EventRecord)
        .where(EventRecord.record_id.in_(set(record_ids)))
        .order_by(EventRecord.occurred_at, EventRecord.id)
    )
    return list(await session.scalars(query))


async def events_of_types(session: AsyncSession, *types: str) -> list[EventRecord]:
    """Of every creator, oldest first. For the metrics of HQ."""
    query = (
        select(EventRecord)
        .where(EventRecord.type.in_(types))
        .order_by(EventRecord.occurred_at, EventRecord.id)
    )
    return list(await session.scalars(query))


async def delete_events_of(session: AsyncSession, creator_id: UUID) -> None:
    """Also what HQ did with their data, such as opening a brand."""
    await session.execute(delete(EventRecord).where(EventRecord.creator_id == creator_id))
