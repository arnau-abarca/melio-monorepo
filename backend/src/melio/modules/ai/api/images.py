"""Creator requests about the images of their brands (tasks 5.10 and 5.12)."""

from enum import StrEnum
from typing import Self
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.infra.schemas import RequestModel
from melio.modules import brands
from melio.modules.ai.application import images
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus

router = APIRouter(prefix="/brands", tags=["Studio: brands"])


class ImageProgress(StrEnum):
    """What a creator needs to know: waiting and being made are the same for them."""

    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


_PROGRESS = {
    ImageStatus.PENDING: ImageProgress.PENDING,
    ImageStatus.RUNNING: ImageProgress.PENDING,
    ImageStatus.SUCCEEDED: ImageProgress.READY,
    ImageStatus.FAILED: ImageProgress.FAILED,
}


class ImageOut(BaseModel):
    id: UUID
    kind: ImageKind
    dish_id: UUID | None = Field(description="Only for the image of a dish")
    status: ImageProgress
    file_id: UUID | None = Field(description="Once it is ready: download it with `/files/{id}`")
    error: str | None = Field(description="Only if it failed: the code of the reason")

    @classmethod
    def from_domain(cls, job: ImageJob) -> Self:
        return cls(
            id=job.id,
            kind=job.kind,
            dish_id=job.dish_id,
            status=_PROGRESS[job.status],
            file_id=job.file_id,
            error=job.error,
        )


@router.post(
    "/{brand_id}/images/{image_id}/retry",
    status_code=202,
    summary="Retry a failed image",
    responses={
        404: {"model": ErrorResponse, "description": "The brand or the image does not exist"},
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
    job = await images.retry_image(ctx, brand_id, image_id, creator_id=creator_id)
    return ImageOut.from_domain(job)


class LogoIn(RequestModel):
    file_id: UUID = Field(
        description="A logo made by Melio for this brand, or one of my own attached images"
    )


@router.post(
    "/{brand_id}/logo",
    summary="Choose the logo of my brand",
    responses={
        404: {"model": ErrorResponse, "description": "The brand or the file does not exist"},
        409: {
            "model": ErrorResponse,
            "description": "`not_a_logo_of_this_brand`, `logo_not_an_image` or `brand_confirmed`",
        },
    },
)
async def choose_logo(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID, body: LogoIn
) -> brands.BrandDetailOut:
    """It can be changed for another one later. Each change is a new version of the brand.

    If it is chosen before accepting the concept, no logos are made.
    """
    view = await images.choose_logo(ctx, brand_id, body.file_id, creator_id=creator_id)
    return brands.BrandDetailOut.from_view(view)
