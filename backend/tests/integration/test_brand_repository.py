"""Brands are saved and read back unchanged (tasks 2.3 and 3.6)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy import delete, select

from melio.infra.database import Database
from melio.kernel.cities import City
from melio.kernel.errors import NotFoundError
from melio.modules.brands.domain.brand import Brand, ConceptUpdate
from melio.modules.brands.domain.catalog import Choice, Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Identity,
    Production,
    Strategy,
)
from melio.modules.brands.domain.menu import DesiredEarnings, Dish, DishUpdate
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.brands.infrastructure.tables import BrandRecord, DishRecord
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros, new_dish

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


async def save(database: Database, brand: Brand) -> None:
    async with database.transaction() as session:
        await BrandRepository(session).save(brand)


async def test_save_and_read_the_details(database: Database) -> None:
    brand = await add(database, uuid7())
    brand.update_details(
        identity=Identity(
            name=said("Opa Güey"),
            story=estimated("One.\n\nTwo."),
            tone_of_voice=estimated("Cheeky"),
            colors=said((Color("#FF6600", "Orange"), Color("#000000"))),
            typography=estimated("Rounded"),
            logo_idea=said("A taco with a moustache"),
            packaging_idea=estimated("A sticker on a kraft box"),
        ),
        strategy=Strategy(
            target_customer=estimated("Students"),
            positioning=said("Fun and quick"),
            value_proposition=estimated("Two cuisines in one"),
        ),
        production=Production(
            equipment=estimated((Choice(Equipment.FRYER), Choice(Equipment.OTHER, "Smoker"))),
            techniques=estimated(("frying", "grilling")),
            complexity=estimated(Complexity(ComplexityLevel.MEDIUM, "Two sauces")),
        ),
    )
    brand.logo_file_id = uuid7()
    await save(database, brand)
    assert await read(database, brand.id, brand.creator_id) == brand

    # An estimate that the creator confirms stops being one.
    brand.update_details(identity=Identity(tone_of_voice=said("Cheeky")))
    await save(database, brand)
    assert await read(database, brand.id, brand.creator_id) == brand


async def test_save_and_read_the_menu(database: Database) -> None:
    brand = await add(database, uuid7())
    taco = Dish(
        id=uuid7(),
        name=said("Gyro taco"),
        description=estimated("Pork gyro in a corn tortilla"),
        main_ingredients=estimated(("pork", "corn tortilla")),
        price=said(euros(1250)),
        own_earnings=euros(200),
    )
    for dish in (taco, new_dish("Bowl", 1000), new_dish("Fries")):
        brand.add_dish(dish)
    await save(database, brand)
    assert await read(database, brand.id, brand.creator_id) == brand

    # Change, remove and add at once: the order of the menu is kept.
    brand.change_dish(brand.dishes[1].id, DishUpdate(price=said(euros(1100))))
    brand.remove_dish(taco.id)
    brand.add_dish(new_dish("Souvlaki", 900))
    await save(database, brand)
    again = await read(database, brand.id, brand.creator_id)
    assert again == brand
    assert [dish.name.value for dish in again.dishes] == ["Bowl", "Fries", "Souvlaki"]
    async with database.transaction() as session:
        assert len((await session.scalars(select(DishRecord))).all()) == 3
        assert await BrandRepository(session).list_newest_first(limit=5) == [brand]


@pytest.mark.parametrize(
    "answer", [None, DesiredEarnings(None), DesiredEarnings(euros(0)), DesiredEarnings(euros(150))]
)
async def test_the_answers_about_earnings_are_told_apart(
    database: Database, answer: DesiredEarnings | None
) -> None:
    brand = await add(database, uuid7())
    brand.desired_earnings = answer
    await save(database, brand)
    assert (await read(database, brand.id, brand.creator_id)).desired_earnings == answer


async def test_deleting_a_brand_deletes_its_dishes(database: Database) -> None:
    brand = await add(database, uuid7())
    brand.add_dish(new_dish())
    await save(database, brand)
    async with database.transaction() as session:
        await session.execute(delete(BrandRecord))
        assert (await session.scalars(select(DishRecord))).all() == []
