"""Saving a change to a brand together with its new version (task 3.7, FR-19)."""

from dataclasses import replace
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

    If nothing that people see is different, there is no new version and it returns None.
    """
    repository = BrandRepository(session)
    saved = await repository.get(brand.id, creator_id=brand.creator_id)
    if saved == brand:
        return None
    await repository.save(brand)
    # The creator's words are only ever added to, so none are lost without a version
    # (founder's decision, 2026-12-25).
    same_view = replace(
        saved, original_words=brand.original_words, city_from_profile=brand.city_from_profile
    )
    if same_view == brand:
        return None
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
