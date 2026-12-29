"""Deleting everything about a creator (task 7.1, FR-33 and FR-34)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from melio.infra.context import Context
from melio.infra.events import delete_events_of
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.partners.infrastructure.repository import CreatorRepository


@dataclass(frozen=True, slots=True)
class Deletion:
    """The proof. Nothing in it leads back to the creator."""

    id: UUID  # new, and not the creator's
    deleted_at: datetime


async def delete_creator(
    ctx: Context, creator_id: UUID, *, actor: ActorType, actor_id: str | None = None
) -> Deletion:
    """In one transaction: either everything goes or nothing does. It cannot be undone.

    Each module removes its own data when it hears `CreatorDeletionRequested`. That event goes
    too, with the rest of the creator's, and only `CreatorDeleted` stays. The contents of the
    files are not in the database, so the worker removes them right afterwards (task 7.2).
    """
    repository = CreatorRepository(ctx.session)
    await repository.get(creator_id)  # "not found" if there is nobody to delete
    now = ctx.clock.now()
    await ctx.publish(
        DomainEvent(
            type="CreatorDeletionRequested",
            record_type="creator",
            record_id=creator_id,
            creator_id=creator_id,
            actor_type=actor,
            actor_id=actor_id,
            occurred_at=now,
        )
    )
    await repository.delete(creator_id)
    await delete_events_of(ctx.session, creator_id)
    deletion = Deletion(id=ctx.ids.new_id(), deleted_at=now)
    await ctx.publish(
        DomainEvent(
            type="CreatorDeleted",
            record_type="deletion",
            record_id=deletion.id,
            creator_id=None,
            actor_type=actor,
            actor_id=actor_id,
            occurred_at=now,
        )
    )
    return deletion
