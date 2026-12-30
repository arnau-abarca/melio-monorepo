"""Removes the conversations and all that belongs to them when a creator is deleted (task 7.1)."""

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.events import EventBus
from melio.kernel.events import DomainEvent
from melio.modules.ai.infrastructure.repository import ConversationRepository


async def _delete(session: AsyncSession, event: DomainEvent) -> None:
    if event.creator_id is not None:
        await ConversationRepository(session).delete_of_creator(event.creator_id)


def register_subscribers(events: EventBus) -> None:
    events.subscribe("CreatorDeletionRequested", _delete)
