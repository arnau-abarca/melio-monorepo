"""A creator's own profile and privacy notice (tasks 1.21 and 1.22)."""

from uuid import UUID

from melio.infra.context import Context
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.partners.domain.creator import Creator, ProfileChanges
from melio.modules.partners.infrastructure.repository import CreatorRepository


async def get_profile(ctx: Context, creator_id: UUID) -> Creator:
    return await CreatorRepository(ctx.session).get(creator_id)


async def correct_profile(ctx: Context, creator_id: UUID, changes: ProfileChanges) -> Creator:
    repository = CreatorRepository(ctx.session)
    creator = await repository.get(creator_id)
    creator.correct(changes, ctx.clock.now())
    await repository.save(creator)
    return creator


async def accept_privacy_notice(ctx: Context, creator_id: UUID) -> Creator:
    """Accepts the current notice. Repeating it changes nothing and records no new event."""
    repository = CreatorRepository(ctx.session)
    creator = await repository.get(creator_id)
    now = ctx.clock.now()
    version = ctx.settings.privacy_notice_version
    is_new = creator.accept_privacy_notice(version, now)
    await repository.save(creator)
    if is_new:
        await ctx.publish(
            DomainEvent(
                type="PrivacyNoticeAccepted",
                record_type="creator",
                record_id=creator_id,
                creator_id=creator_id,
                actor_type=ActorType.CREATOR,
                actor_id=str(creator_id),
                occurred_at=now,
                details={"version": version},
            )
        )
    return creator
