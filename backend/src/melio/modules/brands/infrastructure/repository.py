"""Saves and loads brands with their dishes and versions (tasks 2.3, 3.6 and 3.7)."""

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from melio.kernel.cities import City
from melio.kernel.errors import NotFoundError
from melio.kernel.events import ActorType
from melio.kernel.money import Money
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.counts import ConceptGroup
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Detail,
    Identity,
    Production,
    Strategy,
)
from melio.modules.brands.domain.filters import NO_FILTERS, BrandFilters
from melio.modules.brands.domain.menu import DesiredEarnings, Dish
from melio.modules.brands.domain.recipe import Recipe, RecipeSource
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.filters import conditions
from melio.modules.brands.infrastructure.tables import (
    BrandRecord,
    BrandVersionRecord,
    DishRecord,
    RecipeRecord,
)

_WHOLE = (selectinload(BrandRecord.dishes), selectinload(BrandRecord.recipes))
# Turns a whole brand into JSON and back. Versions already saved must stay readable: a new
# field of the brand needs a default, and renaming or removing one needs a migration.
_COPY = TypeAdapter(Brand)


class BrandRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, brand: Brand) -> None:
        record = BrandRecord(id=brand.id, creator_id=brand.creator_id, created_at=brand.created_at)
        _fill(record, brand)
        record.recipes = []
        self._session.add(record)
        await self._flush_with_recipes(record, brand)

    async def save(self, brand: Brand) -> None:
        """Without a version. Use cases call `save_change` in `application/versions.py`."""
        record = await self._record(brand.id, brand.creator_id)
        _fill(record, brand)
        await self._flush_with_recipes(record, brand)

    async def _flush_with_recipes(self, record: BrandRecord, brand: Brand) -> None:
        """The dishes go first, because recipes link to them."""
        await self._session.flush()
        saved = {recipe.id: recipe for recipe in record.recipes}
        record.recipes = [
            _fill_recipe(saved.get(recipe.id) or RecipeRecord(id=recipe.id), recipe, position)
            for position, recipe in enumerate(brand.recipes, start=1)
        ]
        await self._session.flush()

    async def get(self, brand_id: UUID, *, creator_id: UUID) -> Brand:
        """Another creator's brand is "not found", so nobody learns that it exists."""
        return _to_brand(await self._record(brand_id, creator_id))

    async def get_to_change(self, brand_id: UUID, *, creator_id: UUID) -> Brand:
        """Every way of changing a brand starts here, so that a confirmed one is refused before
        anything else is checked, and always with the same error (FR-28)."""
        brand = await self.get(brand_id, creator_id=creator_id)
        brand.check_editable()
        return brand

    async def get_for_hq(self, brand_id: UUID) -> Brand:
        """Whoever it belongs to. Never use it in a creator's request."""
        record = await self._session.get(BrandRecord, brand_id, options=_WHOLE)
        if record is None:
            raise _not_found()
        return _to_brand(record)

    async def list_newest_first(
        self, *, limit: int, before: UUID | None = None, filters: BrandFilters = NO_FILTERS
    ) -> list[Brand]:
        """Every creator's. IDs sort by creation time, so `before` continues after the last one."""
        query = select(BrandRecord).options(*_WHOLE).where(*conditions(filters))
        query = query.order_by(BrandRecord.id.desc()).limit(limit)
        if before is not None:
            query = query.where(BrandRecord.id < before)
        return [_to_brand(record) for record in await self._session.scalars(query)]

    async def list_for_creator(self, creator_id: UUID) -> list[Brand]:
        query = (
            select(BrandRecord)
            .options(*_WHOLE)
            .where(BrandRecord.creator_id == creator_id)
            .order_by(BrandRecord.id.desc())
        )
        return [_to_brand(record) for record in await self._session.scalars(query)]

    async def count_by_status(
        self, creator_ids: Iterable[UUID]
    ) -> dict[UUID, dict[BrandStatus, int]]:
        """Every creator is in the answer, even without brands."""
        counts: dict[UUID, dict[BrandStatus, int]] = {one: {} for one in creator_ids}
        query = (
            select(BrandRecord.creator_id, BrandRecord.status, func.count())
            .where(BrandRecord.creator_id.in_(counts))
            .group_by(BrandRecord.creator_id, BrandRecord.status)
        )
        for creator_id, status, count in await self._session.execute(query):
            counts[creator_id][BrandStatus(status)] = count
        return counts

    async def count_concepts(self) -> list[ConceptGroup]:
        """Of all the brands where something of the concept is known."""
        kind = (
            BrandRecord.main_cuisine,
            BrandRecord.secondary_cuisine,
            BrandRecord.food_format,
            BrandRecord.city,
        )
        query = (
            select(*kind, func.count())
            .where(or_(BrandRecord.main_cuisine.is_not(None), BrandRecord.food_format.is_not(None)))
            .group_by(*kind)
        )
        return [
            ConceptGroup(
                main_cuisine=Cuisine(main) if main is not None else None,
                secondary_cuisine=Cuisine(secondary) if secondary is not None else None,
                food_format=FoodFormat(food_format) if food_format is not None else None,
                city=city,
                concepts=concepts,
            )
            for main, secondary, food_format, city, concepts in await self._session.execute(query)
        ]

    async def last_version_number(self, brand_id: UUID) -> int:
        """0 if the brand has not changed since it was created."""
        query = select(func.max(BrandVersionRecord.number)).where(
            BrandVersionRecord.brand_id == brand_id
        )
        return await self._session.scalar(query) or 0

    async def add_version(self, brand: Brand, *, actor: ActorType, now: datetime) -> BrandVersion:
        """A copy of the brand as it is now, with the next number."""
        record = BrandVersionRecord(
            brand_id=brand.id,
            number=await self.last_version_number(brand.id) + 1,
            actor_type=actor.value,
            content=_COPY.dump_python(brand, mode="json"),
            created_at=now,
        )
        self._session.add(record)
        await self._session.flush()
        return _to_version(record)

    async def list_versions(self, brand_id: UUID, *, creator_id: UUID) -> list[BrandVersion]:
        """Newest first. The first one is how the brand is now."""
        await self._record(brand_id, creator_id)  # another creator's brand is "not found"
        query = (
            select(BrandVersionRecord)
            .where(BrandVersionRecord.brand_id == brand_id)
            .order_by(BrandVersionRecord.number.desc())
        )
        return [_to_version(record) for record in await self._session.scalars(query)]

    async def delete_of_creator(self, creator_id: UUID) -> None:
        """The database removes their dishes, recipes and versions with them."""
        await self._session.execute(delete(BrandRecord).where(BrandRecord.creator_id == creator_id))

    async def _record(self, brand_id: UUID, creator_id: UUID) -> BrandRecord:
        record = await self._session.get(BrandRecord, brand_id, options=_WHOLE)
        if record is None or record.creator_id != creator_id:
            raise _not_found()
        return record


def _not_found() -> NotFoundError:
    return NotFoundError("This brand does not exist", code="brand_not_found")


def _to_version(record: BrandVersionRecord) -> BrandVersion:
    return BrandVersion(
        number=record.number,
        brand=_COPY.validate_python(record.content),
        actor_type=ActorType(record.actor_type),
        created_at=record.created_at,
    )


def _fill(record: BrandRecord, brand: Brand) -> None:
    main, secondary, food_format = brand.main_cuisine, brand.secondary_cuisine, brand.food_format
    record.status = brand.status.value
    record.main_cuisine = main.value.value if main else None
    record.main_cuisine_description = main.description if main else None
    record.secondary_cuisine = secondary.value.value if secondary else None
    record.secondary_cuisine_description = secondary.description if secondary else None
    record.food_format = food_format.value.value if food_format else None
    record.food_format_description = food_format.description if food_format else None
    record.summary = brand.summary
    record.original_words = list(brand.original_words)
    record.city_as_written = brand.city.as_written if brand.city else None
    record.city = brand.city.standard if brand.city else None
    record.city_from_profile = brand.city_from_profile
    record.market = brand.market.value if brand.market else None
    _fill_details(record, brand)
    earnings = brand.desired_earnings
    record.desired_earnings_not_sure = earnings.not_sure if earnings else None
    record.desired_earnings_minor, record.desired_earnings_currency = _amount(
        earnings.amount if earnings else None
    )
    record.logo_file_id = brand.logo_file_id
    record.concept_accepted_at = brand.concept_accepted_at
    saved = {dish.id: dish for dish in record.dishes}
    record.dishes = [
        _fill_dish(saved.get(dish.id) or DishRecord(id=dish.id), dish, position)
        for position, dish in enumerate(brand.dishes, start=1)
    ]


def _fill_details(record: BrandRecord, brand: Brand) -> None:
    identity, strategy, production = brand.identity, brand.strategy, brand.production
    colors, equipment = _value(identity.colors), _value(production.equipment)
    techniques, complexity = _value(production.techniques), _value(production.complexity)
    record.name = _value(identity.name)
    record.story = _value(identity.story)
    record.tone_of_voice = _value(identity.tone_of_voice)
    record.colors = [{"hex": c.hex, "name": c.name} for c in colors] if colors else None
    record.typography = _value(identity.typography)
    record.logo_idea = _value(identity.logo_idea)
    record.packaging_idea = _value(identity.packaging_idea)
    record.target_customer = _value(strategy.target_customer)
    record.positioning = _value(strategy.positioning)
    record.value_proposition = _value(strategy.value_proposition)
    record.equipment = (
        [{"value": e.value.value, "description": e.description} for e in equipment]
        if equipment
        else None
    )
    record.techniques = list(techniques) if techniques else None
    record.complexity = complexity.level.value if complexity else None
    record.complexity_reason = complexity.reason if complexity else None
    record.estimated_fields = _estimated(
        name=identity.name,
        story=identity.story,
        tone_of_voice=identity.tone_of_voice,
        colors=identity.colors,
        typography=identity.typography,
        logo_idea=identity.logo_idea,
        packaging_idea=identity.packaging_idea,
        target_customer=strategy.target_customer,
        positioning=strategy.positioning,
        value_proposition=strategy.value_proposition,
        equipment=production.equipment,
        techniques=production.techniques,
        complexity=production.complexity,
    )


def _fill_dish(record: DishRecord, dish: Dish, position: int) -> DishRecord:
    ingredients = _value(dish.main_ingredients)
    record.position = position
    record.name = dish.name.value
    record.description = _value(dish.description)
    record.main_ingredients = list(ingredients) if ingredients else None
    record.price_minor, record.price_currency = _amount(_value(dish.price))
    record.estimated_fields = _estimated(
        name=dish.name,
        description=dish.description,
        main_ingredients=dish.main_ingredients,
        price=dish.price,
    )
    record.own_earnings_minor, record.own_earnings_currency = _amount(dish.own_earnings)
    return record


def _fill_recipe(record: RecipeRecord, recipe: Recipe, position: int) -> RecipeRecord:
    record.position = position
    record.name = recipe.name
    record.original_text = recipe.original_text
    record.is_transcription = recipe.is_transcription
    record.adapted_text = recipe.adapted_text
    record.source_message_id = recipe.source.message_id
    record.source_file_id = recipe.source.file_id
    record.dish_id = recipe.dish_id
    return record


def _value[T](detail: Detail[T] | None) -> T | None:
    return detail.value if detail else None


def _estimated(**details: Detail[Any] | None) -> list[str]:
    return [name for name, detail in details.items() if detail and detail.is_estimate]


def _amount(money: Money | None) -> tuple[int | None, str | None]:
    return (money.amount_minor, money.currency) if money else (None, None)


def _money(minor: int | None, currency: str | None) -> Money | None:
    if minor is None or currency is None:
        return None
    return Money(amount_minor=minor, currency=currency)


def _choice[T: StrEnum](
    options: type[T], value: str | None, description: str | None
) -> Choice[T] | None:
    return Choice(options(value), description) if value is not None else None


class _Details:
    """Rebuilds each value together with its mark."""

    def __init__(self, estimated_fields: list[str]) -> None:
        self._estimated = estimated_fields

    def __call__[T](self, field: str, value: T | None) -> Detail[T] | None:
        return Detail(value, is_estimate=field in self._estimated) if value is not None else None


def _to_dish(record: DishRecord) -> Dish:
    detail = _Details(record.estimated_fields)
    ingredients = record.main_ingredients
    return Dish(
        id=record.id,
        name=Detail(record.name, is_estimate="name" in record.estimated_fields),
        description=detail("description", record.description),
        main_ingredients=detail("main_ingredients", tuple(ingredients) if ingredients else None),
        price=detail("price", _money(record.price_minor, record.price_currency)),
        own_earnings=_money(record.own_earnings_minor, record.own_earnings_currency),
    )


def _to_recipe(record: RecipeRecord) -> Recipe:
    return Recipe(
        id=record.id,
        name=record.name,
        original_text=record.original_text,
        is_transcription=record.is_transcription,
        source=RecipeSource(message_id=record.source_message_id, file_id=record.source_file_id),
        adapted_text=record.adapted_text,
        dish_id=record.dish_id,
    )


def _to_production(record: BrandRecord, detail: _Details) -> Production:
    equipment = complexity = None
    if record.equipment is not None:
        equipment = tuple(
            Choice(Equipment(item["value"]), item["description"]) for item in record.equipment
        )
    if record.complexity is not None and record.complexity_reason is not None:
        complexity = Complexity(ComplexityLevel(record.complexity), record.complexity_reason)
    techniques = tuple(record.techniques) if record.techniques is not None else None
    return Production(
        equipment=detail("equipment", equipment),
        techniques=detail("techniques", techniques),
        complexity=detail("complexity", complexity),
    )


def _to_earnings(record: BrandRecord) -> DesiredEarnings | None:
    if record.desired_earnings_not_sure is None:
        return None
    return DesiredEarnings(_money(record.desired_earnings_minor, record.desired_earnings_currency))


def _to_brand(record: BrandRecord) -> Brand:
    city = None
    if record.city_as_written is not None and record.city is not None:
        city = City(as_written=record.city_as_written, standard=record.city)
    detail = _Details(record.estimated_fields)
    colors = None
    if record.colors is not None:
        colors = tuple(Color(color["hex"], color["name"]) for color in record.colors)
    return Brand(
        id=record.id,
        creator_id=record.creator_id,
        status=BrandStatus(record.status),
        main_cuisine=_choice(Cuisine, record.main_cuisine, record.main_cuisine_description),
        secondary_cuisine=_choice(
            Cuisine, record.secondary_cuisine, record.secondary_cuisine_description
        ),
        food_format=_choice(FoodFormat, record.food_format, record.food_format_description),
        summary=record.summary,
        original_words=tuple(record.original_words),
        city=city,
        city_from_profile=record.city_from_profile,
        identity=Identity(
            name=detail("name", record.name),
            story=detail("story", record.story),
            tone_of_voice=detail("tone_of_voice", record.tone_of_voice),
            colors=detail("colors", colors),
            typography=detail("typography", record.typography),
            logo_idea=detail("logo_idea", record.logo_idea),
            packaging_idea=detail("packaging_idea", record.packaging_idea),
        ),
        strategy=Strategy(
            target_customer=detail("target_customer", record.target_customer),
            positioning=detail("positioning", record.positioning),
            value_proposition=detail("value_proposition", record.value_proposition),
        ),
        production=_to_production(record, detail),
        dishes=tuple(_to_dish(dish) for dish in record.dishes),
        recipes=tuple(_to_recipe(recipe) for recipe in record.recipes),
        desired_earnings=_to_earnings(record),
        logo_file_id=record.logo_file_id,
        concept_accepted_at=record.concept_accepted_at,
        created_at=record.created_at,
    )
