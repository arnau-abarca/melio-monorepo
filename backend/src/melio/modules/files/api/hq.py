"""HQ requests about files (task 6.9, C11). HQ finds them by opening a brand."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentHqUser
from melio.modules.files.api.download import DOWNLOAD_RESPONSES, download_response
from melio.modules.files.application import hq

router = APIRouter(prefix="/files", tags=["HQ: files"])


@router.get(
    "/{file_id}",
    summary="Download a creator's file or an image made for them",
    response_class=Response,
    responses=DOWNLOAD_RESPONSES,
)
async def download_file(
    request: Request, ctx: RequestContext, hq_user: CurrentHqUser, file_id: UUID
) -> Response:
    """Its ID comes from opening a brand. Every download is recorded with your name."""
    file = await hq.take_file(ctx, file_id, hq_user=hq_user)
    return await download_response(request, file)
