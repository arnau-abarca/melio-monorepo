"""Opening a brand and its versions (tasks 3.11 and 3.12, FR-19 and FR-21)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules import partners
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.checklist import MissingItem, Stage, missing_items
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandView:
    brand: Brand
    version: int  # 0 if nothing has changed since it was created
    to_accept: tuple[MissingItem, ...]
    to_confirm: tuple[MissingItem, ...]  # everything, including what is in `to_accept`


async def open_brand(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> BrandView:
    return await view_of(
        ctx, await BrandRepository(ctx.session).get(brand_id, creator_id=creator_id)
    )


async def view_of(ctx: Context, brand: Brand) -> BrandView:
    answered = await partners.has_answered_audience(ctx, brand.creator_id)
    return BrandView(
        brand=brand,
        version=await BrandRepository(ctx.session).last_version_number(brand.id),
        to_accept=missing_items(brand, Stage.WRITTEN_CONCEPT),
        to_confirm=missing_items(brand, Stage.CONFIRMATION, audience_answered=answered),
    )


async def list_versions(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> list[BrandVersion]:
    """Newest first. The first one is how the brand is now."""
    return await BrandRepository(ctx.session).list_versions(brand_id, creator_id=creator_id)
