"""HQ requests about brands (tasks 2.21 and 3.12). Filters and exports arrive in phase 6."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from melio.infra.context import RequestContext
from melio.infra.errors import ErrorResponse
from melio.modules.analytics.api.schemas import HqBrandDetailOut, HqBrandPageOut
from melio.modules.analytics.application import brands

router = APIRouter(prefix="/brands", tags=["HQ: brands"])


@router.get("", summary="List brands, newest first, including unfinished ones")
async def list_brands(
    ctx: RequestContext,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> HqBrandPageOut:
    return HqBrandPageOut.from_domain(await brands.list_brands(ctx, limit=limit, before=before))


@router.get(
    "/{brand_id}",
    summary="Open a brand with its versions and conversation",
    responses={404: {"model": ErrorResponse, "description": "The brand does not exist"}},
)
async def open_brand(ctx: RequestContext, brand_id: UUID) -> HqBrandDetailOut:
    return HqBrandDetailOut.from_opened(await brands.open_brand(ctx, brand_id))
