"""A creator opens their brand and its versions (task 3.11, FR-19 and FR-21)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.modules import partners
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.checklist import MissingItem, Stage, missing_items
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandView:
    brand: Brand
    version: int  # 0 if nothing has changed since it was created
    to_accept: tuple[MissingItem, ...]
    to_confirm: tuple[MissingItem, ...]  # everything, including what is in `to_accept`


async def open_brand(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> BrandView:
    repository = BrandRepository(ctx.session)
    brand = await repository.get(brand_id, creator_id=creator_id)
    answered = await partners.has_answered_audience(ctx, creator_id)
    return BrandView(
        brand=brand,
        version=await repository.last_version_number(brand_id),
        to_accept=missing_items(brand, Stage.WRITTEN_CONCEPT),
        to_confirm=missing_items(brand, Stage.CONFIRMATION, audience_answered=answered),
    )


async def list_versions(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> list[BrandVersion]:
    """Newest first. The first one is how the brand is now."""
    return await BrandRepository(ctx.session).list_versions(brand_id, creator_id=creator_id)
