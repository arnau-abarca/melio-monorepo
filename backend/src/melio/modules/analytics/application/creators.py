"""Creators as HQ sees them: with how many brands they have (task 6.7, FR-29)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules import brands, partners


@dataclass(frozen=True, slots=True, kw_only=True)
class HqCreator:
    creator: partners.Creator
    brands: brands.BrandCount


@dataclass(frozen=True, slots=True, kw_only=True)
class HqCreatorPage:
    items: list[HqCreator]
    next_before: UUID | None  # None on the last page


async def list_creators(ctx: Context, *, limit: int, before: UUID | None = None) -> HqCreatorPage:
    """All of them, newest first, including those who never started a brand."""
    page = await partners.list_creators(ctx, limit=limit, before=before)
    counts = await brands.count_brands(ctx, [creator.id for creator in page.creators])
    return HqCreatorPage(
        items=[HqCreator(creator=one, brands=counts[one.id]) for one in page.creators],
        next_before=page.next_before,
    )


async def all_creators(ctx: Context) -> list[HqCreator]:
    found: list[HqCreator] = []
    before = None
    while True:
        page = await list_creators(ctx, limit=100, before=before)
        found += page.items
        if (before := page.next_before) is None:
            return found
