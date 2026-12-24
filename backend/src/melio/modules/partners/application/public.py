"""What other modules may ask about a creator (task 1.23)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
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


async def has_accepted_current_privacy_notice(ctx: Context, creator_id: UUID) -> bool:
    creator = await CreatorRepository(ctx.session).get(creator_id)
    return creator.has_accepted(ctx.settings.privacy_notice_version)


async def record_creator_activity(ctx: Context, creator_id: UUID) -> None:
    """Restarts the 12 months after which a creator's data is deleted (FR-34)."""
    repository = CreatorRepository(ctx.session)
    creator = await repository.get(creator_id)
    creator.record_activity(ctx.clock.now())
    await repository.save(creator)
