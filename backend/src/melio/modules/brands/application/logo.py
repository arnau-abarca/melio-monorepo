"""Choosing the logo of a brand (task 5.12, C8 and FR-24)."""

from collections.abc import Collection
from typing import Literal
from uuid import UUID

from melio.infra.agent_actions import ActionScope
from melio.infra.context import Context
from melio.kernel.errors import ConflictError, NotFoundError
from melio.kernel.events import ActorType
from melio.modules import files
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.application.view import BrandView, view_of
from melio.modules.brands.infrastructure.repository import BrandRepository


async def check_logo(
    ctx: Context, file_id: UUID, *, generated_logos: Collection[UUID], creator_id: UUID
) -> None:
    """One of the creator's own images, or a logo that Melio made for this brand.

    `ai` says which logos those are, because this module does not know how images are made.
    """
    file = await files.get_file(ctx, file_id, creator_id=creator_id)
    if file.is_generated:
        if file.id not in generated_logos:
            raise ConflictError(
                "This image is not one of the logos of this brand", code="not_a_logo_of_this_brand"
            )
    elif file.read_as is not files.ReadAs.IMAGE:
        raise ConflictError(
            "The logo must be an image that can be opened: PNG, JPG or WebP",
            code="logo_not_an_image",
        )


async def choose_logo(
    ctx: Context,
    brand_id: UUID,
    file_id: UUID,
    *,
    generated_logos: Collection[UUID],
    creator_id: UUID,
    actor: ActorType,
) -> BrandView:
    """It can be changed for another one until the brand is confirmed."""
    brand = await BrandRepository(ctx.session).get_to_change(brand_id, creator_id=creator_id)
    await check_logo(ctx, file_id, generated_logos=generated_logos, creator_id=creator_id)
    brand.choose_logo(file_id)
    await save_change(ctx.session, ctx.events, brand, actor=actor, now=ctx.clock.now())
    return await view_of(ctx, brand)


async def logo_with_number(
    ctx: Context, scope: ActionScope, source: Literal["file", "generated"], number: int
) -> UUID:
    """The agent never sees IDs: it says the number of an attached file or of a made logo."""
    if source == "file":
        attached = await files.list_files(ctx, scope.conversation_id, creator_id=scope.creator_id)
        if not 1 <= number <= len(attached):
            raise NotFoundError(
                "There is no file with this number",
                code="file_not_found",
                details={"files": len(attached)},
            )
        file_id = attached[number - 1].id
    else:
        ready = [n for n, logo in enumerate(scope.generated_logos, start=1) if logo is not None]
        logo = scope.generated_logos[number - 1] if number in ready else None
        if logo is None:
            raise NotFoundError(
                "There is no finished logo with this number",
                code="logo_not_found",
                details={"finished_logos": ready},
            )
        file_id = logo
    made = [logo for logo in scope.generated_logos if logo is not None]
    await check_logo(ctx, file_id, generated_logos=made, creator_id=scope.creator_id)
    return file_id
