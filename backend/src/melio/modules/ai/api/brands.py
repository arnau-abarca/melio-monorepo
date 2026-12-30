"""Creator requests about a brand together with its images (tasks 3.11, 5.6, 5.10, 5.12, 5.13
and 6.1).

They are here because `brands` does not know how images are made.
"""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field

from melio.infra.context import Context, RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.infra.schemas import RequestModel
from melio.kernel.errors import ConflictError
from melio.modules import brands
from melio.modules.ai.api.schemas import ImageOut
from melio.modules.ai.application import images
from melio.modules.ai.application.hq import get_conversations_of_brands
from melio.modules.ai.turns import TurnRunner

router = APIRouter(
    prefix="/brands",
    tags=["Studio: brands"],
    responses={404: {"model": ErrorResponse, "description": "`brand_not_found`"}},
)


class BrandWithImagesOut(brands.BrandDetailOut):
    images: list[ImageOut] = Field(
        description="In the order in which they were asked for. Empty until the written concept "
        "is accepted. Ask again after a few seconds while any of them is `pending`."
    )


async def _with_images(ctx: Context, view: brands.BrandView) -> BrandWithImagesOut:
    found = await images.images_of_brand(ctx, view.brand.id)
    return BrandWithImagesOut(
        **brands.BrandDetailOut.from_view(view).model_dump(),
        images=[ImageOut.from_domain(image) for image in found],
    )


@router.get("/{brand_id}", summary="See my brand, its images and what is still missing")
async def open_brand(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID
) -> BrandWithImagesOut:
    """Everything in the brand as it is now. It is a draft until the creator confirms it.

    `missing` says what it needs before accepting the concept and before confirming.
    """
    return await _with_images(ctx, await brands.open_brand(ctx, brand_id, creator_id=creator_id))


@router.post(
    "/{brand_id}/accept-concept",
    summary="Accept the written concept",
    responses={
        409: {
            "model": ErrorResponse,
            "description": "`concept_incomplete`, with the list in `details.missing`, or "
            "`brand_confirmed`",
        }
    },
)
async def accept_concept(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID
) -> BrandWithImagesOut:
    """Only the creator can do it, never the assistant. The logos and images are made next, in
    the background.

    What it needs is in `missing.to_accept` of the brand. Accepting again changes nothing,
    and it is refused once the brand is confirmed.
    """
    view = await brands.accept_concept(ctx, brand_id, creator_id=creator_id)
    return await _with_images(ctx, view)


@router.post(
    "/{brand_id}/images/{image_id}/retry",
    status_code=202,
    summary="Retry a failed image",
    responses={
        404: {"model": ErrorResponse, "description": "`brand_not_found` or `image_not_found`"},
        409: {
            "model": ErrorResponse,
            "description": "`image_status_conflict` if it has not failed, `too_many_images` or "
            "`brand_confirmed`",
        },
    },
)
async def retry_image(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID, image_id: UUID
) -> ImageOut:
    """It is made again in the background, usually in less than a minute, so the answer is
    `pending`."""
    image = await images.retry_image(ctx, brand_id, image_id, creator_id=creator_id)
    return ImageOut.from_domain(image)


class LogoIn(RequestModel):
    file_id: UUID = Field(
        description="A logo made by Melio for this brand, or one of my own attached images"
    )


@router.post(
    "/{brand_id}/logo",
    summary="Choose the logo of my brand",
    responses={
        404: {"model": ErrorResponse, "description": "`brand_not_found` or `file_not_found`"},
        409: {
            "model": ErrorResponse,
            "description": "`not_a_logo_of_this_brand`, `logo_not_an_image` or `brand_confirmed`",
        },
    },
)
async def choose_logo(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID, body: LogoIn
) -> BrandWithImagesOut:
    """It can be changed for another one later. Each change is a new version of the brand.

    If it is chosen before accepting the concept, no logos are made.
    """
    view = await images.choose_logo(ctx, brand_id, body.file_id, creator_id=creator_id)
    return await _with_images(ctx, view)


@router.post(
    "/{brand_id}/confirm",
    summary="Confirm my brand",
    responses={
        409: {
            "model": ErrorResponse,
            "description": "`brand_incomplete`, with the list in `details.missing`, or "
            "`reply_in_progress`",
        }
    },
)
async def confirm_brand(
    request: Request, ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID
) -> BrandWithImagesOut:
    """Only the creator can do it, never the assistant. A confirmed brand cannot be changed.

    What it needs is in `missing.to_confirm` of the brand. The audience answers are in my
    profile. Confirming again changes nothing.

    It is refused while the assistant is replying, because the reply may still change the brand.
    """
    # A message is reserved inside its own transaction, so none can start between this and the end.
    turns: TurnRunner = request.app.state.turns
    opened = await brands.open_brand(ctx, brand_id, creator_id=creator_id)
    conversation = (await get_conversations_of_brands(ctx, [brand_id])).get(brand_id)
    if (
        not opened.brand.is_confirmed
        and conversation is not None
        and turns.is_replying(conversation.id)
    ):
        raise ConflictError(
            "Wait until the reply has finished, then confirm", code="reply_in_progress"
        )
    view = await brands.confirm_brand(ctx, brand_id, creator_id=creator_id)
    return await _with_images(ctx, view)
