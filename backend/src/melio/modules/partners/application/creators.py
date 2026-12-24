"""Creating and listing creators (task 1.20)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.kernel.cities import City
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.partners.domain.creator import Creator, SocialAccount
from melio.modules.partners.infrastructure.repository import CreatorRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class NewCreator:
    email: str
    social_account: SocialAccount
    name: str | None = None
    city: City | None = None
    is_internal_tester: bool = False


@dataclass(frozen=True, slots=True)
class CreatorPage:
    creators: list[Creator]
    next_before: UUID | None  # None on the last page


async def create_creator(ctx: Context, new: NewCreator, *, hq_user: str) -> Creator:
    now = ctx.clock.now()
    creator = Creator.create(
        id=ctx.ids.new_id(),
        email=new.email,
        social_account=new.social_account,
        name=new.name,
        city=new.city,
        is_internal_tester=new.is_internal_tester,
        now=now,
    )
    await CreatorRepository(ctx.session).add(creator)
    await ctx.publish(
        DomainEvent(
            type="CreatorCreated",
            record_type="creator",
            record_id=creator.id,
            creator_id=creator.id,
            actor_type=ActorType.HQ,
            actor_id=hq_user,
            occurred_at=now,
        )
    )
    return creator


async def list_creators(ctx: Context, *, limit: int, before: UUID | None = None) -> CreatorPage:
    # One extra tells us whether there is another page.
    found = await CreatorRepository(ctx.session).list_newest_first(limit=limit + 1, before=before)
    page = found[:limit]
    return CreatorPage(page, next_before=page[-1].id if len(found) > limit else None)
