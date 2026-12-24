"""Creator requests about their own profile (tasks 1.21 and 1.22).

The creator always comes from the login, never from the address or the body, so nobody
can reach another profile.
"""

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.modules.partners.api.schemas import PrivacyAcceptanceIn, ProfileChangesIn, ProfileOut
from melio.modules.partners.application import profile

router = APIRouter(
    prefix="/profile",
    tags=["Studio: profile"],
    responses={404: {"model": ErrorResponse, "description": "The creator does not exist"}},
)


@router.get("", summary="Show my profile")
async def get_profile(ctx: RequestContext, creator_id: CurrentCreatorId) -> ProfileOut:
    creator = await profile.get_profile(ctx, creator_id)
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)


@router.patch(
    "",
    summary="Correct my details or answer the audience questions",
    responses={409: {"model": ErrorResponse, "description": "The email is already used"}},
)
async def correct_profile(
    ctx: RequestContext, creator_id: CurrentCreatorId, body: ProfileChangesIn
) -> ProfileOut:
    creator = await profile.correct_profile(ctx, creator_id, body.to_domain())
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)


@router.post(
    "/privacy-acceptance",
    summary="Accept the current privacy notice",
    responses={
        409: {"model": ErrorResponse, "description": "The version sent is not the current one"}
    },
)
async def accept_privacy_notice(
    ctx: RequestContext, creator_id: CurrentCreatorId, body: PrivacyAcceptanceIn
) -> ProfileOut:
    creator = await profile.accept_privacy_notice(ctx, creator_id, version=body.version)
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)
