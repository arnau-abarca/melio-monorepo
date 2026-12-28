"""Creator requests about their brands (tasks 3.11 and 5.6)."""

from uuid import UUID

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.infra.dev_login import CurrentCreatorId
from melio.infra.errors import ErrorResponse
from melio.modules.brands.api.schemas import BrandDetailOut, BrandVersionListOut, BrandVersionOut
from melio.modules.brands.application import acceptance, view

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
) -> BrandDetailOut:
    """Only the creator can do it, never the assistant. The logos and images come next.

    What it needs is in `missing.to_accept` of the brand. Accepting again changes nothing.
    """
    return BrandDetailOut.from_view(
        await acceptance.accept_concept(ctx, brand_id, creator_id=creator_id)
    )
