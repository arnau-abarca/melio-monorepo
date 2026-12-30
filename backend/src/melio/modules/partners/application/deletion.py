"""Deleting everything about a creator, at their request or after 12 months without activity
(tasks 7.1 and 7.5, FR-33 and FR-34)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog

from melio.infra.context import Context, OpenContext
from melio.infra.events import delete_events_of
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.partners.infrastructure.repository import CreatorRepository

logger = structlog.get_logger("melio.partners")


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


async def delete_inactive_creators(open_context: OpenContext) -> None:
    """The worker calls it once a day. Each creator has their own transaction, so a problem with
    one does not keep the others."""
    async with open_context() as ctx:
        limit = _a_year_before(ctx.clock.now())
        inactive = await CreatorRepository(ctx.session).inactive_since(limit)
    deleted = 0
    for creator_id in inactive:
        try:
            async with open_context() as ctx:
                creator = await CreatorRepository(ctx.session).get(creator_id)
                if creator.last_activity_at > limit:
                    continue  # they came back just now
                await delete_creator(ctx, creator_id, actor=ActorType.SYSTEM)
            deleted += 1
        except Exception as error:
            # Tried again the next day.
            logger.error("inactive_creator_not_deleted", error=type(error).__name__)
    if inactive:
        logger.info("inactive_creators_deleted", count=deleted)


def _a_year_before(now: datetime) -> datetime:
    try:
        return now.replace(year=now.year - 1)
    except ValueError:  # 29 February
        return now.replace(year=now.year - 1, day=28)
