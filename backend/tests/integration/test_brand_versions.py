"""Every change to a brand keeps a complete copy (task 3.7, FR-19)."""

from datetime import timedelta
from uuid import uuid7

import pytest
from sqlalchemy import delete, select

from melio.infra.context import Context
from melio.infra.events import EventRecord
from melio.kernel.cities import City
from melio.kernel.clock import FixedClock
from melio.kernel.errors import NotFoundError
from melio.kernel.events import ActorType
from melio.modules import brands
from melio.modules.brands.application.versions import save_change
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Equipment
from melio.modules.brands.domain.details import (
    Color,
    Complexity,
    ComplexityLevel,
    Identity,
    Production,
    Strategy,
)
from melio.modules.brands.domain.menu import DesiredEarnings, Dish, DishUpdate
from melio.modules.brands.domain.version import BrandVersion
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.brands.infrastructure.tables import BrandRecord, BrandVersionRecord
from melio.modules.partners.application.profile import correct_profile
from melio.modules.partners.domain.creator import Creator
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros, new_dish


@pytest.fixture
async def brand(ctx: Context, ana: Creator) -> Brand:
    return await brands.create_empty_brand(ctx, ana.id)


async def change(
    ctx: Context, brand: Brand, actor: ActorType = ActorType.AGENT
) -> BrandVersion | None:
    return await save_change(ctx.session, ctx.events, brand, actor=actor, now=ctx.clock.now())


async def versions(ctx: Context, brand: Brand) -> list[BrandVersion]:
    ctx.session.expire_all()  # read them again from the database
    return await BrandRepository(ctx.session).list_versions(brand.id, creator_id=brand.creator_id)


async def events(ctx: Context) -> list[EventRecord]:
    query = select(EventRecord).where(EventRecord.type == "BrandVersionCreated")
    return list(await ctx.session.scalars(query.order_by(EventRecord.id)))


async def test_changing_a_dish_keeps_the_previous_version(
    ctx: Context, clock: FixedClock, brand: Brand
) -> None:
    taco = new_dish("Gyro taco", 1250)
    brand.add_dish(taco)
    first = await change(ctx, brand)
    before = clock.now()

    clock.advance(timedelta(minutes=5))
    update = DishUpdate(name=said("Souvlaki taco"), price=said(euros(1100)))
    brand.change_dish(taco.id, update)
    second = await change(ctx, brand, ActorType.CREATOR)

    newest, oldest = await versions(ctx, brand)
    assert (newest, oldest) == (second, first)
    assert (newest.number, newest.actor_type) == (2, ActorType.CREATOR)
    assert (oldest.number, oldest.actor_type) == (1, ActorType.AGENT)
    assert (oldest.created_at, newest.created_at) == (before, clock.now())
    assert oldest.brand.dishes == (taco,)
    assert newest.brand == brand
    assert newest.brand.dishes[0].price == said(euros(1100))

    found = await events(ctx)
    assert [e.details for e in found] == [{"version": 1}, {"version": 2}]
    assert [e.actor_type for e in found] == [ActorType.AGENT, ActorType.CREATOR]
    assert {(e.record_id, e.creator_id) for e in found} == {(brand.id, brand.creator_id)}


async def test_a_version_is_a_complete_copy(ctx: Context, brand: Brand) -> None:
    await brands.save_restaurant_concept(
        ctx,
        brand.id,
        brands.ConceptInput(
            original_words="Peruvian and Greek",
            main_cuisine="other",
            main_cuisine_description="Peruvian",
            secondary_cuisine="Greek",
            food_format="bowls",
            summary="Ceviche bowls with a Greek touch.",
            city="badalona",
        ),
        creator_id=brand.creator_id,
        actor=ActorType.AGENT,
    )
    brand = await brands.get_brand(ctx, brand.id, creator_id=brand.creator_id)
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
    brand.add_dish(
        Dish(
            id=uuid7(),
            name=said("Ceviche"),
            description=estimated("With feta"),
            main_ingredients=estimated(("sea bass", "feta")),
            price=estimated(euros(1250)),
            own_earnings=euros(200),
        )
    )
    brand.set_desired_earnings(DesiredEarnings(euros(150)))
    brand.logo_file_id = uuid7()
    await change(ctx, brand)
    assert (await versions(ctx, brand))[0].brand == brand


async def test_versions_from_before_the_logo_and_packaging_ideas_can_be_read(
    ctx: Context, brand: Brand
) -> None:
    brand.update_details(identity=Identity(name=said("Opa")))
    await change(ctx, brand)
    [record] = await ctx.session.scalars(select(BrandVersionRecord))
    new = {"logo_idea", "packaging_idea"}
    identity = {k: v for k, v in record.content["identity"].items() if k not in new}
    record.content = record.content | {"identity": identity}
    await ctx.session.flush()
    assert (await versions(ctx, brand))[0].brand == brand


async def test_versions_from_before_the_recipes_can_be_read(ctx: Context, brand: Brand) -> None:
    brand.add_dish(new_dish())
    await change(ctx, brand)
    [record] = await ctx.session.scalars(select(BrandVersionRecord))
    record.content = {k: v for k, v in record.content.items() if k != "recipes"}
    await ctx.session.flush()
    assert (await versions(ctx, brand))[0].brand == brand


async def test_not_asked_and_not_sure_are_told_apart(ctx: Context, brand: Brand) -> None:
    brand.add_dish(new_dish())
    await change(ctx, brand)
    brand.set_desired_earnings(DesiredEarnings(None))
    await change(ctx, brand)
    newest, oldest = await versions(ctx, brand)
    assert oldest.brand.desired_earnings is None
    assert newest.brand.desired_earnings == DesiredEarnings(None)


async def test_without_changes_there_is_no_version(ctx: Context, brand: Brand) -> None:
    assert await versions(ctx, brand) == []  # an empty brand has none yet
    assert await change(ctx, brand) is None
    brand.add_dish(new_dish())
    await change(ctx, brand)
    assert await change(ctx, brand) is None
    assert len(await versions(ctx, brand)) == len(await events(ctx)) == 1


async def test_saving_the_concept_creates_a_version(ctx: Context, brand: Brand) -> None:
    concept = brands.ConceptInput(original_words="Greek food", main_cuisine="Greek")
    for _ in range(2):  # the second time, nothing is new
        saved = await brands.save_restaurant_concept(
            ctx, brand.id, concept, creator_id=brand.creator_id, actor=ActorType.AGENT
        )
    [version] = await versions(ctx, brand)
    assert (version.brand, version.actor_type) == (saved, ActorType.AGENT)


async def test_new_words_alone_are_kept_without_a_version(ctx: Context, brand: Brand) -> None:
    for words, city in (("Greek food", None), ("yes, perfect!", None), ("in Barcelona", "BCN")):
        await brands.save_restaurant_concept(
            ctx,
            brand.id,
            brands.ConceptInput(original_words=words, main_cuisine="Greek", city=city),
            creator_id=brand.creator_id,
            actor=ActorType.AGENT,
        )
    assert len(await versions(ctx, brand)) == len(await events(ctx)) == 1
    saved = await brands.get_brand(ctx, brand.id, creator_id=brand.creator_id)
    assert saved.original_words == ("Greek food", "yes, perfect!", "in Barcelona")
    assert not saved.city_from_profile  # the same city, but now it is the brand's own


async def test_a_corrected_profile_city_creates_a_version_of_the_drafts(
    ctx: Context, ana: Creator, brand: Brand
) -> None:
    confirmed = await brands.create_empty_brand(ctx, ana.id)
    confirmed.status = BrandStatus.CONFIRMED
    await BrandRepository(ctx.session).save(confirmed)

    await correct_profile(ctx, ana.id, {"city": City.from_text("Badalona")})
    [version] = await versions(ctx, brand)
    assert version.brand.city == City("Badalona", "Badalona")
    assert version.actor_type is ActorType.CREATOR
    assert await versions(ctx, confirmed) == []


async def test_each_brand_has_its_own_numbers(ctx: Context, ana: Creator, brand: Brand) -> None:
    other = await brands.create_empty_brand(ctx, ana.id)
    for one in (brand, other):
        one.add_dish(new_dish())
        await change(ctx, one)
    assert [v.number for v in await versions(ctx, other)] == [1]


async def test_another_creator_cannot_see_the_versions(ctx: Context, brand: Brand) -> None:
    with pytest.raises(NotFoundError):
        await BrandRepository(ctx.session).list_versions(brand.id, creator_id=uuid7())


async def test_deleting_a_brand_deletes_its_versions(ctx: Context, brand: Brand) -> None:
    brand.add_dish(new_dish())
    await change(ctx, brand)
    await ctx.session.execute(delete(BrandRecord))
    assert (await ctx.session.scalars(select(BrandVersionRecord))).all() == []
