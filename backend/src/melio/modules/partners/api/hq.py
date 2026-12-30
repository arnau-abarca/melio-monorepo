"""HQ creates and deletes creators (tasks 1.20 and 7.3). `analytics` lists them, together with
their brands."""

from uuid import UUID

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentHqUser
from melio.infra.errors import ErrorResponse
from melio.kernel.cities import City
from melio.kernel.events import ActorType
from melio.modules.partners.api.schemas import CreateCreatorIn, DeletionOut, HqCreatorOut
from melio.modules.partners.application import creators, deletion

router = APIRouter(prefix="/creators", tags=["HQ: creators"])


@router.post(
    "",
    status_code=201,
    summary="Create a creator",
    responses={409: {"model": ErrorResponse, "description": "`email_taken`"}},
)
async def create_creator(
    ctx: RequestContext, hq_user: CurrentHqUser, body: CreateCreatorIn
) -> HqCreatorOut:
    """A creator can only use the Studio once HQ has created them here. The `id` of the answer is
    what they send to say who they are, until there is a real login.

    Their audience and the privacy notice are left for them to answer.
    """
    new = creators.NewCreator(
        email=body.email,
        social_account=body.social_account.to_domain(),
        name=body.name,
        city=City.from_text(body.city) if body.city is not None else None,
        is_internal_tester=body.is_internal_tester,
    )
    return HqCreatorOut.from_domain(await creators.create_creator(ctx, new, hq_user=hq_user))


@router.delete(
    "/{creator_id}",
    summary="Delete everything about a creator",
    responses={404: {"model": ErrorResponse, "description": "`creator_not_found`"}},
)
async def delete_creator(
    ctx: RequestContext, hq_user: CurrentHqUser, creator_id: UUID
) -> DeletionOut:
    """**It cannot be undone.** Their profile, brands, conversations, files and history are deleted,
    also what HQ did with them. The files leave the storage a moment later.

    Only the answer is kept, with who asked for it, as proof that it was done.
    """
    done = await deletion.delete_creator(ctx, creator_id, actor=ActorType.HQ, actor_id=hq_user)
    return DeletionOut(id=done.id, deleted_at=done.deleted_at)
