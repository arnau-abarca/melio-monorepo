"""Creating an empty brand and saving its restaurant concept (task 2.4, FR-9 to FR-12)."""

from dataclasses import dataclass
from functools import partial
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import Context
from melio.infra.events import EventBus
from melio.kernel.cities import City
from melio.kernel.events import ActorType, DomainEvent
from melio.modules import partners
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.domain.brand import Brand, ConceptUpdate
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat, choose
from melio.modules.brands.infrastructure.repository import BrandRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ConceptInput:
    """The concept as plain text, for example from the agent. Nothing is checked yet."""

    original_words: str
    main_cuisine: str | None = None
    main_cuisine_description: str | None = None
    secondary_cuisine: str | None = None
    secondary_cuisine_description: str | None = None
    food_format: str | None = None
    food_format_description: str | None = None
    summary: str | None = None
    city: str | None = None

    def check(self) -> ConceptUpdate:
        """Checks the values against the fixed lists."""

        def cuisine(value: str | None, description: str | None) -> Choice[Cuisine] | None:
            return choose(Cuisine, value, description) if value is not None else None

        return ConceptUpdate(
            original_words=self.original_words,
            main_cuisine=cuisine(self.main_cuisine, self.main_cuisine_description),
            secondary_cuisine=cuisine(self.secondary_cuisine, self.secondary_cuisine_description),
            food_format=choose(FoodFormat, self.food_format, self.food_format_description)
            if self.food_format is not None
            else None,
            summary=self.summary,
            city=City.from_text(self.city) if self.city is not None else None,
        )


async def get_brand(ctx: Context, brand_id: UUID, *, creator_id: UUID) -> Brand:
    return await BrandRepository(ctx.session).get(brand_id, creator_id=creator_id)


async def read_brand(session: AsyncSession, brand_id: UUID, *, creator_id: UUID) -> Brand:
    """Like `get_brand`, for the subscribers of an event, which only have the transaction."""
    return await BrandRepository(session).get(brand_id, creator_id=creator_id)


async def list_brands(ctx: Context, *, creator_id: UUID) -> list[Brand]:
    return await BrandRepository(ctx.session).list_for_creator(creator_id)


async def create_empty_brand(ctx: Context, creator_id: UUID) -> Brand:
    """It is filled in as the creator talks. It starts with the city in their profile."""
    brand = Brand.create(
        id=ctx.ids.new_id(),
        creator_id=creator_id,
        profile_city=await partners.get_creator_city(ctx.session, creator_id),
        now=ctx.clock.now(),
    )
    await BrandRepository(ctx.session).add(brand)
    return brand


async def save_restaurant_concept(
    ctx: Context, brand_id: UUID, concept: ConceptInput, *, creator_id: UUID, actor: ActorType
) -> Brand:
    """Saves what is known so far, so HQ has it even if the creator never finishes (FR-10).

    Records `ConceptIdentified` when the main cuisine is first known, and again each time
    the creator changes direction.
    """
    brand = await BrandRepository(ctx.session).get_to_change(brand_id, creator_id=creator_id)
    changed = brand.update_concept(concept.check())
    now = ctx.clock.now()
    await save_change(ctx.session, ctx.events, brand, actor=actor, now=now)
    if changed and brand.main_cuisine is not None:
        secondary, food_format = brand.secondary_cuisine, brand.food_format
        await ctx.publish(
            DomainEvent(
                type="ConceptIdentified",
                record_type="brand",
                record_id=brand.id,
                creator_id=creator_id,
                actor_type=actor,
                occurred_at=now,
                details={
                    "main_cuisine": brand.main_cuisine.value.value,
                    "secondary_cuisine": secondary.value.value if secondary else None,
                    "food_format": food_format.value.value if food_format else None,
                },
            )
        )
    return brand


async def _follow_profile_city(events: EventBus, session: AsyncSession, event: DomainEvent) -> None:
    if event.creator_id is None or "city" not in event.details["fields"]:
        return
    city = await partners.get_creator_city(session, event.creator_id)
    for brand in await BrandRepository(session).list_for_creator(event.creator_id):
        brand.follow_profile_city(city)
        await save_change(session, events, brand, actor=event.actor_type, now=event.occurred_at)


def register_subscribers(events: EventBus) -> None:
    events.subscribe("CreatorProfileCorrected", partial(_follow_profile_city, events))
