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
    responses={404: {"model": ErrorResponse, "description": "`creator_not_found`"}},
)


@router.get("", summary="Show my profile")
async def get_profile(ctx: RequestContext, creator_id: CurrentCreatorId) -> ProfileOut:
    """Also says whether the creator still has to accept the privacy notice, in
    `privacy_notice.accepted`."""
    creator = await profile.get_profile(ctx, creator_id)
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)


@router.patch(
    "",
    summary="Correct my details or answer the audience questions",
    responses={409: {"model": ErrorResponse, "description": "`email_taken`"}},
)
async def correct_profile(
    ctx: RequestContext, creator_id: CurrentCreatorId, body: ProfileChangesIn
) -> ProfileOut:
    """Send only what changes: the rest stays as it is.

    The audience questions are `follower_range` and `main_audience`. Both are needed before
    confirming a brand.
    """
    creator = await profile.correct_profile(ctx, creator_id, body.to_domain())
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)


@router.post(
    "/privacy-acceptance",
    summary="Accept the current privacy notice",
    responses={
        409: {
            "model": ErrorResponse,
            "description": "`privacy_notice_outdated`: the version sent is not the current one, "
            "which is in `details.current_version`",
        }
    },
)
async def accept_privacy_notice(
    ctx: RequestContext, creator_id: CurrentCreatorId, body: PrivacyAcceptanceIn
) -> ProfileOut:
    """It is needed before starting a conversation. Send the version that the creator has just
    read. Accepting it again changes nothing.
    """
    creator = await profile.accept_privacy_notice(ctx, creator_id, version=body.version)
    return ProfileOut.from_domain(creator, current_notice=ctx.settings.privacy_notice_version)
