"""Removes the records of the files when a creator is deleted (task 7.1)."""

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.events import EventBus
from melio.kernel.events import DomainEvent
from melio.modules.files.infrastructure.repository import FileRepository


async def _delete(session: AsyncSession, event: DomainEvent) -> None:
    if event.creator_id is not None:
        await FileRepository(session).delete_of_creator(event.creator_id)


def register_subscribers(events: EventBus) -> None:
    events.subscribe("CreatorDeletionRequested", _delete)
