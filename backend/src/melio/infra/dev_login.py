"""Local stand-in for login (task 1.13, choice C2). It proves nothing about who is calling.

Creator requests send `X-Dev-Creator-Id` and HQ requests send `X-Dev-HQ-User`. Both
can be filled in with the Authorize button on `/docs`. The authentication spec
replaces this file.
"""

from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import APIKeyHeader

from melio.infra.settings import Settings
from melio.kernel.errors import NotAuthenticatedError

_creator_header = APIKeyHeader(
    name="X-Dev-Creator-Id", scheme_name="DevCreator", auto_error=False,
    description="Local testing only: the ID of the creator who is acting",
)  # fmt: skip
_hq_header = APIKeyHeader(
    name="X-Dev-HQ-User", scheme_name="DevHQ", auto_error=False,
    description="Local testing only: the name of the HQ team member who is acting",
)  # fmt: skip


def refuse_outside_local(settings: Settings) -> None:
    if settings.environment not in ("local", "test"):
        raise RuntimeError(
            "Melio cannot start: the local login stand-in is active, and it only works when "
            f"MELIO_ENVIRONMENT is local or test (now: {settings.environment})"
        )


async def current_creator_id(value: Annotated[str | None, Depends(_creator_header)]) -> UUID:
    if value is None:
        raise NotAuthenticatedError("The X-Dev-Creator-Id header is required")
    try:
        return UUID(value)
    except ValueError:
        raise NotAuthenticatedError("X-Dev-Creator-Id is not a valid ID") from None


async def current_hq_user(value: Annotated[str | None, Depends(_hq_header)]) -> str:
    user = (value or "").strip()
    if not user:
        raise NotAuthenticatedError("The X-Dev-HQ-User header is required")
    if len(user) > 100:
        raise NotAuthenticatedError("X-Dev-HQ-User is too long")
    return user


CurrentCreatorId = Annotated[UUID, Depends(current_creator_id)]
CurrentHqUser = Annotated[str, Depends(current_hq_user)]
