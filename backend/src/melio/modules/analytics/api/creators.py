"""HQ requests that show creators with their brands (tasks 1.20, 6.7 and 6.8).

They are here because `partners`, which creates them, does not know about brands.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from melio.infra.context import RequestContext
from melio.infra.csv_files import CSV_RESPONSE, csv_response
from melio.infra.dev_login import CurrentHqUser
from melio.modules.analytics.api.exports import creators_to_csv
from melio.modules.analytics.api.schemas import PAGE_SIZE, PREVIOUS_PAGE, HqCreatorPageOut
from melio.modules.analytics.application import access, creators

router = APIRouter(prefix="/creators", tags=["HQ: creators"])


@router.get("", summary="List creators, newest first")
async def list_creators(
    ctx: RequestContext,
    limit: Annotated[int, Query(ge=1, le=100, description=PAGE_SIZE)] = 50,
    before: Annotated[UUID | None, Query(description=PREVIOUS_PAGE)] = None,
) -> HqCreatorPageOut:
    """All of them, including those who never started a brand."""
    return HqCreatorPageOut.from_domain(
        await creators.list_creators(ctx, limit=limit, before=before)
    )


@router.get(
    "/export",
    summary="Export all creators to a spreadsheet",
    response_class=Response,
    responses=CSV_RESPONSE,
)
async def export_creators(ctx: RequestContext, hq_user: CurrentHqUser) -> Response:
    """One row per creator, with their contact details: be careful who you share it with.

    Every export is recorded with your name.
    """
    found = await creators.all_creators(ctx)
    await access.record_creator_export(ctx, hq_user=hq_user, creators=len(found))
    name = f"melio-creator-export-{ctx.clock.now():%Y-%m-%d}.csv"
    return csv_response(creators_to_csv(found), name)
