"""Filling in and changing a brand little by little (tasks 3.8 and 3.9)."""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context
from melio.kernel.events import ActorType
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.domain.brand import Brand
from melio.modules.brands.domain.details import Identity, Production, Strategy
from melio.modules.brands.domain.menu import DesiredEarnings, Dish, DishUpdate
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class BrandDraft:
    """What is new. Anything left out stays as it was."""

    identity: Identity | None = None
    strategy: Strategy | None = None
    production: Production | None = None
    # Dishes are found by name, which does not repeat within a menu.
    remove_dishes: tuple[str, ...] = ()
    change_dishes: tuple[tuple[str, DishUpdate], ...] = ()
    add_dishes: tuple[Dish, ...] = ()
    logo_file_id: UUID | None = None  # already checked, in `application/logo.py`


async def save_brand_draft(
    ctx: Context, brand_id: UUID, draft: BrandDraft, *, creator_id: UUID, actor: ActorType
) -> Brand:
    """Saves everything or, if any part is wrong, nothing."""
    brand = await BrandRepository(ctx.session).get_to_change(brand_id, creator_id=creator_id)
    brand.update_details(
        identity=draft.identity, strategy=draft.strategy, production=draft.production
    )
    # Removing goes first, so that a full menu can swap a dish for another.
    for name in draft.remove_dishes:
        brand.remove_dish(brand.dish_named(name).id)
    for name, update in draft.change_dishes:
        brand.change_dish(brand.dish_named(name).id, update)
    for dish in draft.add_dishes:
        brand.add_dish(dish)
    if draft.logo_file_id is not None:
        brand.choose_logo(draft.logo_file_id)
    await save_change(ctx.session, ctx.events, brand, actor=actor, now=ctx.clock.now())
    return brand


async def set_desired_earnings(
    ctx: Context,
    brand_id: UUID,
    answer: DesiredEarnings,
    *,
    dish_name: str | None = None,
    creator_id: UUID,
    actor: ActorType,
) -> Brand:
    """For the whole menu or, with a name, for one dish (FR-20 to FR-22).

    "Not sure" about one dish removes its own amount, so the one for the menu applies to it.
    """
    brand = await BrandRepository(ctx.session).get_to_change(brand_id, creator_id=creator_id)
    if dish_name is None:
        brand.set_desired_earnings(answer)
    else:
        brand.set_dish_earnings(brand.dish_named(dish_name).id, answer.amount)
    await save_change(ctx.session, ctx.events, brand, actor=actor, now=ctx.clock.now())
    return brand
