"""The record of what HQ opens and exports (task 6.8).

It is saved together with the request: if it cannot be recorded, nothing is shown.
"""

from collections.abc import Mapping
from typing import Any

from melio.infra.context import Context
from melio.kernel.events import ActorType, DomainEvent
from melio.modules import brands


async def record_brand_view(ctx: Context, brand: brands.Brand, *, hq_user: str) -> None:
    await ctx.publish(
        DomainEvent(
            type="BrandViewed",
            record_type="brand",
            record_id=brand.id,
            creator_id=brand.creator_id,
            actor_type=ActorType.HQ,
            actor_id=hq_user,
            occurred_at=ctx.clock.now(),
        )
    )


async def record_brand_export(
    ctx: Context, *, hq_user: str, level: str, filters: Mapping[str, Any], brands: int
) -> None:
    """`filters` are the ones that HQ sent, as they wrote them."""
    details = {"level": level, "filters": dict(filters), "brands": brands}
    await _record_export(ctx, "BrandsExported", hq_user, details)


async def record_creator_export(ctx: Context, *, hq_user: str, creators: int) -> None:
    """This export has no filters: it is always all the creators."""
    await _record_export(ctx, "CreatorDataExported", hq_user, {"creators": creators})


async def _record_export(
    ctx: Context, event_type: str, hq_user: str, details: Mapping[str, Any]
) -> None:
    await ctx.publish(
        DomainEvent(
            type=event_type,
            record_type="export",
            record_id=ctx.ids.new_id(),  # the file is not kept, so this only names the export
            creator_id=None,  # about many of them
            actor_type=ActorType.HQ,
            actor_id=hq_user,
            occurred_at=ctx.clock.now(),
            details=details,
        )
    )
