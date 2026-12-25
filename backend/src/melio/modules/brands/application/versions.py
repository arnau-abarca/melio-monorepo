"""Saving a change to a brand together with its new version (task 3.7, FR-19)."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.events import EventBus
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.repository import BrandRepository


async def save_change(
    session: AsyncSession, events: EventBus, brand: Brand, *, actor: ActorType, now: datetime
) -> BrandVersion | None:
    """Every use case that changes a brand saves it here, so no change is left without a version.

    If nothing is different from what was saved, there is no new version and it returns None.
    """
    repository = BrandRepository(session)
    if await repository.get(brand.id, creator_id=brand.creator_id) == brand:
        return None
    await repository.save(brand)
    version = await repository.add_version(brand, actor=actor, now=now)
    await events.publish(
        session,
        DomainEvent(
            type="BrandVersionCreated",
            record_type="brand",
            record_id=brand.id,
            creator_id=brand.creator_id,
            actor_type=actor,
            occurred_at=now,
            details={"version": version.number},
        ),
    )
    return version
