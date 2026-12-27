"""What other modules may ask about a creator (task 1.23)."""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import Context
from melio.kernel.cities import City
from melio.modules.partners.domain.creator import Creator
from melio.modules.partners.infrastructure.repository import CreatorRepository


@dataclass(frozen=True, slots=True)
class CreatorForAi:
    """The only creator details that may reach an AI provider (FR-4).

    Never add the name, email, social account or ID here.
    """

    city: str | None
    follower_range: str | None
    main_audience_city: str | None
    main_audience_not_sure: bool


async def get_creator_for_ai(ctx: Context, creator_id: UUID) -> CreatorForAi:
    creator = await CreatorRepository(ctx.session).get(creator_id)
    audience = creator.main_audience
    return CreatorForAi(
        city=creator.city.standard if creator.city else None,
        follower_range=creator.follower_range.value if creator.follower_range else None,
        main_audience_city=audience.city.standard if audience and audience.city else None,
        main_audience_not_sure=audience.not_sure if audience else False,
    )


async def get_creator_city(session: AsyncSession, creator_id: UUID) -> City | None:
    """Takes only the session, so that event subscribers can use it too."""
    return (await CreatorRepository(session).get(creator_id)).city


async def has_accepted_current_privacy_notice(ctx: Context, creator_id: UUID) -> bool:
    creator = await CreatorRepository(ctx.session).get(creator_id)
    return creator.has_accepted(ctx.settings.privacy_notice_version)


async def has_answered_audience(ctx: Context, creator_id: UUID) -> bool:
    """Both questions (FR-2). "Not sure" is an answer."""
    creator = await CreatorRepository(ctx.session).get(creator_id)
    return creator.follower_range is not None and creator.main_audience is not None


async def is_internal_tester(ctx: Context, creator_id: UUID) -> bool:
    return (await CreatorRepository(ctx.session).get(creator_id)).is_internal_tester


async def get_creators(ctx: Context, creator_ids: Iterable[UUID]) -> dict[UUID, Creator]:
    """Full profiles, by ID, for HQ only. They have contact details, so never send them to an AI."""
    return await CreatorRepository(ctx.session).get_many(creator_ids)


async def record_creator_activity(ctx: Context, creator_id: UUID) -> None:
    """Restarts the 12 months after which a creator's data is deleted (FR-34)."""
    repository = CreatorRepository(ctx.session)
    creator = await repository.get(creator_id)
    creator.record_activity(ctx.clock.now())
    await repository.save(creator)
