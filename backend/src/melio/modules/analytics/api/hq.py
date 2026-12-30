"""HQ requests about brands (tasks 2.21, 3.12, 6.4, 6.6, 6.8 and 6.9)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from melio.infra.context import RequestContext
from melio.infra.csv_files import CSV_RESPONSE, csv_response
from melio.infra.dev_login import CurrentHqUser
from melio.infra.errors import ErrorResponse
from melio.modules.analytics.api.exports import brands_to_csv
from melio.modules.analytics.api.schemas import (
    BrandExportIn,
    BrandListIn,
    HqBrandDetailOut,
    HqBrandPageOut,
)
from melio.modules.analytics.application import access, brands

router = APIRouter(prefix="/brands", tags=["HQ: brands"])


@router.get("", summary="List brands, newest first, including unfinished ones")
async def list_brands(
    ctx: RequestContext, asked: Annotated[BrandListIn, Query()]
) -> HqBrandPageOut:
    """A brand must meet all the filters that are sent."""
    page = await brands.list_brands(ctx, asked.to_domain(), limit=asked.limit, before=asked.before)
    return HqBrandPageOut.from_domain(page)


# Before `/{brand_id}`, which would take "export" for an ID.
@router.get(
    "/export",
    summary="Export brands to a spreadsheet",
    response_class=Response,
    responses=CSV_RESPONSE,
)
async def export_brands(
    ctx: RequestContext, hq_user: CurrentHqUser, asked: Annotated[BrandExportIn, Query()]
) -> Response:
    """The same filters as the list, and without pages: every brand that meets them.

    With `level=dish` there is one row for each dish of those brands, with the desired earnings
    that apply to it. A brand without dishes has no rows there.

    Every export is recorded with your name and the filters.
    """
    found = await brands.all_brands(ctx, asked.to_domain())
    await access.record_brand_export(
        ctx, hq_user=hq_user, level=asked.level.value, filters=asked.sent(), brands=len(found)
    )
    name = f"melio-{asked.level.value}-export-{ctx.clock.now():%Y-%m-%d}.csv"
    return csv_response(brands_to_csv(found, asked.level), name)


@router.get(
    "/{brand_id}",
    summary="Open a brand with everything about it",
    responses={404: {"model": ErrorResponse, "description": "`brand_not_found`"}},
)
async def open_brand(
    ctx: RequestContext, hq_user: CurrentHqUser, brand_id: UUID
) -> HqBrandDetailOut:
    """The brand and its creator, versions, conversation, files, images and history.

    Every time that somebody opens a brand is recorded with their name.
    """
    return HqBrandDetailOut.from_opened(await brands.open_brand(ctx, brand_id, hq_user=hq_user))
