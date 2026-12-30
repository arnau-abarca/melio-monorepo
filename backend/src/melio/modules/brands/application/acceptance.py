"""The creator accepts the written concept (task 5.6, C9). Only a person can: there is no
action of the agent for this."""

from uuid import UUID

from melio.infra.context import Context
from melio.kernel.events import ActorType, DomainEvent
from melio.modules import partners
from melio.modules.brands.application.view import BrandView, view_of
from melio.modules.brands.domain.checklist import Stage, check_complete, missing_items
from melio.modules.brands.infrastructure.repository import BrandRepository


async def accept_concept(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> BrandView:
    """Accepting it again changes nothing, so whatever `ConceptAccepted` starts happens once.
    A confirmed brand is refused, like any other change.

    It is not a new version, because the brand itself does not change.
    """
    repository = BrandRepository(ctx.session)
    brand = await repository.get_to_change(brand_id, creator_id=creator_id)
    await partners.record_creator_activity(ctx, creator_id)
    if brand.concept_accepted_at is not None:
        return await view_of(ctx, brand)
    check_complete(
        missing_items(brand, Stage.WRITTEN_CONCEPT),
        code="concept_incomplete",
        message="The written concept is not complete yet",
    )
    now = ctx.clock.now()
    brand.accept_concept(now)
    await repository.save(brand)
    await ctx.publish(
        DomainEvent(
            type="ConceptAccepted",
            record_type="brand",
            record_id=brand.id,
            creator_id=creator_id,
            actor_type=ActorType.CREATOR,
            occurred_at=now,
            details={"version": await repository.last_version_number(brand.id)},
        )
    )
    return await view_of(ctx, brand)
