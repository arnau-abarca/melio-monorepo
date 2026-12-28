"""Brands as HQ sees them: with their creator and conversation (tasks 2.21, 3.12, 6.4, 6.6 and 6.8).

Each module is asked once per page, not once per brand.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules import ai, brands, partners
from melio.modules.analytics.application.access import record_brand_view


@dataclass(frozen=True, slots=True, kw_only=True)
class HqBrand:
    brand: brands.Brand
    creator: partners.Creator
    conversation: ai.Conversation


@dataclass(frozen=True, slots=True, kw_only=True)
class HqBrandPage:
    items: list[HqBrand]
    next_before: UUID | None  # None on the last page


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenedBrand:
    found: HqBrand
    view: brands.BrandView
    versions: list[brands.BrandVersion]  # newest first
    messages: list[ai.VisibleMessage]
    ai_cost_micro_usd: int


async def _with_details(ctx: Context, found: Sequence[brands.Brand]) -> list[HqBrand]:
    creators = await partners.get_creators(ctx, [brand.creator_id for brand in found])
    conversations = await ai.get_conversations_of_brands(ctx, [brand.id for brand in found])
    return [
        HqBrand(
            brand=brand,
            creator=creators[brand.creator_id],
            conversation=conversations[brand.id],
        )
        for brand in found
    ]


async def list_brands(
    ctx: Context, filters: brands.BrandFilters, *, limit: int, before: UUID | None = None
) -> HqBrandPage:
    page = await brands.list_brands_for_hq(ctx, limit=limit, before=before, filters=filters)
    return HqBrandPage(items=await _with_details(ctx, page.brands), next_before=page.next_before)


async def all_brands(ctx: Context, filters: brands.BrandFilters) -> list[HqBrand]:
    """Every brand that meets the filters, newest first."""
    found: list[HqBrand] = []
    before = None
    while True:
        page = await list_brands(ctx, filters, limit=100, before=before)
        found += page.items
        if (before := page.next_before) is None:
            return found


async def open_brand(ctx: Context, brand_id: UUID, *, hq_user: str) -> OpenedBrand:
    view = await brands.open_brand_for_hq(ctx, brand_id)
    [found] = await _with_details(ctx, [view.brand])
    opened = OpenedBrand(
        found=found,
        view=view,
        versions=await brands.list_versions(ctx, brand_id, creator_id=found.creator.id),
        messages=await ai.get_visible_messages(ctx, found.conversation.id),
        ai_cost_micro_usd=await ai.get_ai_cost_micro_usd(ctx, found.conversation.id),
    )
    await record_brand_view(ctx, view.brand, hq_user=hq_user)
    return opened
