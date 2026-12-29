"""Reading every creator's brands (tasks 2.21, 3.12, 6.4, 6.7 and 6.10). For HQ only."""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules.brands.application.view import BrandView, view_of
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.counts import ConceptCounts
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


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandCount:
    total: int = 0  # including unfinished ones
    confirmed: int = 0


async def count_brands(ctx: Context, creator_ids: Iterable[UUID]) -> dict[UUID, BrandCount]:
    """Of each of these creators, including those who have none."""
    counts = await BrandRepository(ctx.session).count_by_status(creator_ids)
    return {
        creator_id: BrandCount(
            total=sum(by_status.values()), confirmed=by_status.get(BrandStatus.CONFIRMED, 0)
        )
        for creator_id, by_status in counts.items()
    }


async def count_concepts(ctx: Context) -> ConceptCounts:
    """Including unfinished ones (FR-31)."""
    return ConceptCounts.of(await BrandRepository(ctx.session).count_concepts())


async def get_brand_for_hq(ctx: Context, brand_id: UUID) -> Brand:
    return await BrandRepository(ctx.session).get_for_hq(brand_id)


async def open_brand_for_hq(ctx: Context, brand_id: UUID) -> BrandView:
    """With the same list of what is missing as the creator sees."""
    return await view_of(ctx, await get_brand_for_hq(ctx, brand_id))
