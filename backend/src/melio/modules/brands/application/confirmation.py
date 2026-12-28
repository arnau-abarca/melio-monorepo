"""The creator confirms the brand (task 6.1, FR-27 and FR-28). Only a person can: there is no
action of the agent for this."""

from uuid import UUID

from melio.infra.context import Context
from melio.kernel.events import ActorType, DomainEvent
from melio.modules import partners
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.application.view import BrandView, view_of
from melio.modules.brands.domain.brand import BrandStatus
from melio.modules.brands.domain.checklist import check_complete
from melio.modules.brands.infrastructure.repository import BrandRepository


async def confirm_brand(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> BrandView:
    """Confirming it again changes nothing, so `BrandConfirmed` is recorded once.

    The confirmed brand is its last version.
    """
    repository = BrandRepository(ctx.session)
    brand = await repository.get(brand_id, creator_id=creator_id)
    view = await view_of(ctx, brand)
    if brand.status is BrandStatus.CONFIRMED:
        return view
    check_complete(
        view.to_confirm, code="brand_incomplete", message="The brand is not complete yet"
    )
    now = ctx.clock.now()
    brand.confirm()
    await save_change(ctx.session, ctx.events, brand, actor=ActorType.CREATOR, now=now)
    await partners.record_creator_activity(ctx, creator_id)
    await ctx.publish(
        DomainEvent(
            type="BrandConfirmed",
            record_type="brand",
            record_id=brand.id,
            creator_id=creator_id,
            actor_type=ActorType.CREATOR,
            occurred_at=now,
            details={"version": await repository.last_version_number(brand.id)},
        )
    )
    return await view_of(ctx, brand)
