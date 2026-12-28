"""Creator requests about their files (task 4.5). They are attached in a conversation."""

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Request, Response

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.modules.files.application import reading
from melio.modules.files.domain.file import FileType
from melio.modules.files.ports import FileStorage

router = APIRouter(prefix="/files", tags=["Studio: files"])

_MEDIA_TYPES = {
    FileType.PNG: "image/png",
    FileType.JPG: "image/jpeg",
    FileType.WEBP: "image/webp",
    FileType.PDF: "application/pdf",
    FileType.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    FileType.TXT: "text/plain",
    FileType.MD: "text/markdown",
}


@router.get(
    "/{file_id}",
    summary="Download one of my files",
    response_class=Response,
    responses={
        200: {
            "description": "The original file",
            "content": {"application/octet-stream": {"schema": {"type": "string"}}},
        },
        404: {"model": ErrorResponse, "description": "The file does not exist"},
    },
)
async def download_file(
    request: Request, ctx: RequestContext, creator_id: CurrentCreatorId, file_id: UUID
) -> Response:
    file = await reading.get_file(ctx, file_id, creator_id=creator_id)
    storage: FileStorage = request.app.state.storage
    return Response(
        await storage.read(file.location),
        media_type=_MEDIA_TYPES[file.type],
        headers={
            # Always a download, and never taken for something else, such as a web page.
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.name, safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )
