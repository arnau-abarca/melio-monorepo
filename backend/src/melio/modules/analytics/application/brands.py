"""Brands as HQ sees them: with their creator and conversation (tasks 2.21, 3.12, 6.4, 6.6,
6.8 and 6.9).

Each module is asked once per page, not once per brand.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.infra.events import EventRecord, events_about
from melio.modules import ai, brands, files, partners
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
    files: list[files.CreatorFile]  # attached here, and the logo even if it was elsewhere
    images: list[ai.BrandImage]  # made by Melio, or on their way
    ai_cost_micro_usd: int
    events: list[EventRecord]  # oldest first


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
    conversation = found.conversation
    attached = await files.list_files(ctx, conversation.id, creator_id=found.creator.id)
    images = await ai.images_of_brand(ctx, brand_id)
    logo_id = view.brand.logo_file_id
    here = {file.id for file in attached} | {image.job.file_id for image in images}
    if logo_id is not None and logo_id not in here:  # attached in another conversation
        logo = await files.get_file(ctx, logo_id, creator_id=found.creator.id)
        attached = sorted([*attached, logo], key=lambda file: file.id)
    opened = OpenedBrand(
        found=found,
        view=view,
        versions=await brands.list_versions(ctx, brand_id, creator_id=found.creator.id),
        messages=await ai.get_visible_messages(ctx, conversation.id),
        files=attached,
        images=images,
        ai_cost_micro_usd=await ai.get_ai_cost_micro_usd(ctx, conversation.id),
        events=await events_about(
            ctx.session,
            [
                brand_id,
                conversation.id,
                *(file.id for file in attached),
                *(image.job.id for image in images),
                *(image.job.file_id for image in images if image.job.file_id is not None),
            ],
        ),
    )
    await record_brand_view(ctx, view.brand, hq_user=hq_user)
    return opened
