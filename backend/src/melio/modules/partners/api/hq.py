"""HQ creates creators (task 1.20). `analytics` lists them, together with their brands."""

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentHqUser
from melio.infra.errors import ErrorResponse
from melio.kernel.cities import City
from melio.modules.partners.api.schemas import CreateCreatorIn, HqCreatorOut
from melio.modules.partners.application import creators

router = APIRouter(prefix="/creators", tags=["HQ: creators"])


@router.post(
    "",
    status_code=201,
    summary="Create a creator",
    responses={409: {"model": ErrorResponse, "description": "The email is already used"}},
)
async def create_creator(
    ctx: RequestContext, hq_user: CurrentHqUser, body: CreateCreatorIn
) -> HqCreatorOut:
    new = creators.NewCreator(
        email=body.email,
        social_account=body.social_account.to_domain(),
        name=body.name,
        city=City.from_text(body.city) if body.city is not None else None,
        is_internal_tester=body.is_internal_tester,
    )
    return HqCreatorOut.from_domain(await creators.create_creator(ctx, new, hq_user=hq_user))
