"""Reading every creator's brands (tasks 2.21, 3.12 and 6.4). For HQ only."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules.brands.application.view import BrandView, view_of
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.filters import NO_FILTERS, BrandFilters
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True)
class BrandPage:
    brands: list[Brand]
    next_before: UUID | None  # None on the last page


async def list_brands_for_hq(
    ctx: Context, *, limit: int, before: UUID | None = None, filters: BrandFilters = NO_FILTERS
) -> BrandPage:
    """Newest first, including unfinished brands (FR-10)."""
    # One extra tells us whether there is another page.
    found = await BrandRepository(ctx.session).list_newest_first(
        limit=limit + 1, before=before, filters=filters
    )
    page = found[:limit]
    return BrandPage(page, next_before=page[-1].id if len(found) > limit else None)


async def get_brand_for_hq(ctx: Context, brand_id: UUID) -> Brand:
    return await BrandRepository(ctx.session).get_for_hq(brand_id)


async def open_brand_for_hq(ctx: Context, brand_id: UUID) -> BrandView:
    """With the same list of what is missing as the creator sees."""
    return await view_of(ctx, await get_brand_for_hq(ctx, brand_id))
