"""How a file is downloaded, by its creator or by HQ (tasks 4.5 and 6.9)."""

from typing import Any
from urllib.parse import quote

from fastapi import Request, Response

from melio.infra.errors import ErrorResponse
from melio.modules.files.domain.file import CreatorFile, FileType
from melio.modules.files.ports import FileStorage

_MEDIA_TYPES = {
    FileType.PNG: "image/png",
    FileType.JPG: "image/jpeg",
    FileType.WEBP: "image/webp",
    FileType.PDF: "application/pdf",
    FileType.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    FileType.TXT: "text/plain",
    FileType.MD: "text/markdown",
}

DOWNLOAD_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "The original file, with its own type, such as `image/png`",
        "content": {"application/octet-stream": {"schema": {"type": "string"}}},
    },
    404: {"model": ErrorResponse, "description": "`file_not_found`"},
}


async def download_response(request: Request, file: CreatorFile) -> Response:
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
