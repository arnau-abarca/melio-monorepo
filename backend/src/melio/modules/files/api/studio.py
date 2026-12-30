"""Creator requests about their files (task 4.5). They are attached in a conversation."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.modules.files.api.download import DOWNLOAD_RESPONSES, download_response
from melio.modules.files.application import reading

router = APIRouter(prefix="/files", tags=["Studio: files"])


@router.get(
    "/{file_id}",
    summary="Download one of my files or images",
    response_class=Response,
    responses=DOWNLOAD_RESPONSES,
)
async def download_file(
    request: Request, ctx: RequestContext, creator_id: CurrentCreatorId, file_id: UUID
) -> Response:
    """What I attached, or an image that Melio made for me. It is always a download, with its
    original name, and never opens as a page."""
    file = await reading.get_file(ctx, file_id, creator_id=creator_id)
    return await download_response(request, file)
