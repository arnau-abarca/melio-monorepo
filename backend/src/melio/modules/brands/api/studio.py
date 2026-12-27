"""Creator requests about their brands (task 3.11)."""

from uuid import UUID

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.modules.brands.api.schemas import BrandDetailOut, BrandVersionListOut, BrandVersionOut
from melio.modules.brands.application import view

router = APIRouter(
    prefix="/brands",
    tags=["Studio: brands"],
    responses={404: {"model": ErrorResponse, "description": "The brand does not exist"}},
)


@router.get("/{brand_id}", summary="See my brand and what is still missing")
async def open_brand(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID
) -> BrandDetailOut:
    return BrandDetailOut.from_view(await view.open_brand(ctx, brand_id, creator_id=creator_id))


@router.get("/{brand_id}/versions", summary="See the versions of my brand")
async def list_versions(
    ctx: RequestContext, creator_id: CurrentCreatorId, brand_id: UUID
) -> BrandVersionListOut:
    """Newest first: the first one is how the brand is now, and the rest are earlier ones.
    A brand that has not changed since it was created has none.
    """
    found = await view.list_versions(ctx, brand_id, creator_id=creator_id)
    return BrandVersionListOut(items=[BrandVersionOut.from_domain(version) for version in found])
