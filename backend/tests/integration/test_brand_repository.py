"""Brands are saved and read back unchanged (task 2.3)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy import select

from melio.infra.database import Database
from melio.kernel.cities import City
from melio.kernel.errors import NotFoundError
from melio.modules.brands.domain.brand import Brand, ConceptUpdate
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.brands.infrastructure.tables import BrandRecord

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)


async def add(database: Database, creator_id: UUID, city: str | None = None) -> Brand:
    profile_city = City.from_text(city) if city else None
    brand = Brand.create(id=uuid7(), creator_id=creator_id, profile_city=profile_city, now=NOW)
    async with database.transaction() as session:
        await BrandRepository(session).add(brand)
    return brand


async def read(database: Database, brand_id: UUID, creator_id: UUID) -> Brand:
    async with database.transaction() as session:
        return await BrandRepository(session).get(brand_id, creator_id=creator_id)


async def test_save_and_read_a_brand(database: Database) -> None:
    brand = await add(database, uuid7())
    assert await read(database, brand.id, brand.creator_id) == brand  # still empty

    brand.update_concept(
        ConceptUpdate(
            original_words="a Peruvian-Mexican place",
            main_cuisine=Choice(Cuisine.OTHER, "Peruvian"),
            secondary_cuisine=Choice(Cuisine.MEXICAN),
            food_format=Choice(FoodFormat.OTHER, "ceviche"),
            summary="Peruvian ceviche with Mexican salsas.",
            city=City.from_text("badalona"),
        )
    )
    async with database.transaction() as session:
        await BrandRepository(session).save(brand)
    assert await read(database, brand.id, brand.creator_id) == brand

    async with database.transaction() as session:
        record = (await session.scalars(select(BrandRecord))).one()
    assert (record.city_as_written, record.city, record.market) == ("badalona", "Badalona", "other")
    assert (record.main_cuisine, record.main_cuisine_description) == ("other", "Peruvian")


async def test_another_creators_brand_is_not_found(database: Database) -> None:
    brand = await add(database, uuid7())
    with pytest.raises(NotFoundError):
        await read(database, brand.id, uuid7())
    with pytest.raises(NotFoundError):
        await read(database, uuid7(), brand.creator_id)


async def test_list_only_the_creators_brands(database: Database) -> None:
    ana, eva = uuid7(), uuid7()
    first, second = await add(database, ana), await add(database, ana, "BCN")
    await add(database, eva)
    async with database.transaction() as session:
        assert await BrandRepository(session).list_for_creator(ana) == [second, first]
