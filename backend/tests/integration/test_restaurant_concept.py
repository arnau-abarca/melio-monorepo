"""Creating a brand and saving its concept (task 2.4)."""

from typing import Any
from uuid import uuid7

import pytest
from sqlalchemy import select

from melio.infra.context import Context
from melio.infra.events import EventRecord
from melio.kernel.cities import City
from melio.kernel.errors import DomainError, NotFoundError, ValidationFailedError
from melio.kernel.events import ActorType
from melio.modules import brands
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.infrastructure.repository import BrandRepository
from melio.modules.partners.application.profile import correct_profile
from melio.modules.partners.domain.creator import Creator

WORDS = "a Greek-Mexican place with funny branding"
FUSION = brands.ConceptInput(
    original_words=WORDS,
    main_cuisine="Greek",
    secondary_cuisine="Mexican",
    food_format="tacos and burritos",
    summary="Greek tacos with a sense of humour.",
)


@pytest.fixture
async def brand(ctx: Context, ana: Creator) -> Brand:
    return await brands.create_empty_brand(ctx, ana.id)


async def save(ctx: Context, brand: Brand, concept: brands.ConceptInput) -> Brand:
    return await brands.save_restaurant_concept(
        ctx, brand.id, concept, creator_id=brand.creator_id, actor=ActorType.AGENT
    )


async def stored(ctx: Context, brand: Brand) -> Brand:
    ctx.session.expire_all()  # read it again from the database
    return await BrandRepository(ctx.session).get(brand.id, creator_id=brand.creator_id)


async def identified(ctx: Context) -> list[dict[str, Any]]:
    query = select(EventRecord).where(EventRecord.type == "ConceptIdentified")
    return [e.details for e in await ctx.session.scalars(query.order_by(EventRecord.id))]


async def test_an_empty_brand_starts_with_the_profile_city(ctx: Context, brand: Brand) -> None:
    found = await stored(ctx, brand)
    assert found.main_cuisine is None
    assert found.city == City("BCN", "Barcelona")
    assert await identified(ctx) == []


async def test_a_brand_needs_an_existing_creator(ctx: Context) -> None:
    with pytest.raises(NotFoundError):
        await brands.create_empty_brand(ctx, uuid7())


async def test_save_a_fusion(ctx: Context, brand: Brand) -> None:
    saved = await save(ctx, brand, FUSION)
    assert await stored(ctx, brand) == saved
    assert saved.is_fusion
    assert saved.original_words == (WORDS,)
    assert await identified(ctx) == [
        {
            "main_cuisine": "Greek",
            "secondary_cuisine": "Mexican",
            "food_format": "tacos and burritos",
        }
    ]
    [event] = await ctx.session.scalars(
        select(EventRecord).where(EventRecord.type == "ConceptIdentified")
    )
    assert (event.record_id, event.creator_id) == (brand.id, brand.creator_id)
    assert event.actor_type is ActorType.AGENT


async def test_change_direction(ctx: Context, brand: Brand) -> None:
    await save(ctx, brand, FUSION)
    italian = brands.ConceptInput(
        original_words="better Italian", main_cuisine="Italian", food_format="pasta"
    )
    await save(ctx, brand, italian)
    found = await stored(ctx, brand)
    assert found.main_cuisine is not None
    assert found.main_cuisine.value == "Italian"
    assert not found.is_fusion
    assert found.original_words == (WORDS, "better Italian")
    assert [details["main_cuisine"] for details in await identified(ctx)] == ["Greek", "Italian"]


async def test_the_same_concept_is_recorded_once(ctx: Context, brand: Brand) -> None:
    await save(ctx, brand, FUSION)
    await save(ctx, brand, brands.ConceptInput(original_words="yes!", summary="Funny Greek tacos."))
    assert len(await identified(ctx)) == 1


async def test_only_a_format_is_saved_but_not_yet_identified(ctx: Context, brand: Brand) -> None:
    await save(ctx, brand, brands.ConceptInput(original_words="a pizza place", food_format="pizza"))
    assert (await stored(ctx, brand)).food_format is not None
    assert await identified(ctx) == []


@pytest.mark.parametrize(
    "wrong",
    [
        brands.ConceptInput(original_words=WORDS, main_cuisine="Klingon", food_format="pizza"),
        brands.ConceptInput(original_words=WORDS, main_cuisine="Greek", food_format="soup"),
        brands.ConceptInput(original_words=WORDS, main_cuisine="other"),
        brands.ConceptInput(original_words=WORDS, main_cuisine="Greek", city="ana@example.com"),
    ],
)
async def test_wrong_values_save_nothing(
    ctx: Context, brand: Brand, wrong: brands.ConceptInput
) -> None:
    with pytest.raises(ValidationFailedError):
        await save(ctx, brand, wrong)
    assert await stored(ctx, brand) == brand
    assert await identified(ctx) == []


async def test_another_creator_cannot_change_it(ctx: Context, brand: Brand) -> None:
    with pytest.raises(NotFoundError):
        await brands.save_restaurant_concept(
            ctx, brand.id, FUSION, creator_id=uuid7(), actor=ActorType.AGENT
        )
    assert await stored(ctx, brand) == brand


async def test_drafts_follow_a_corrected_profile_city(
    ctx: Context, ana: Creator, brand: Brand
) -> None:
    own_city = await brands.create_empty_brand(ctx, ana.id)
    valencia = brands.ConceptInput(original_words="x", main_cuisine="Greek", city="Valencia")
    await save(ctx, own_city, valencia)
    confirmed = await brands.create_empty_brand(ctx, ana.id)
    confirmed.status = BrandStatus.CONFIRMED
    await BrandRepository(ctx.session).save(confirmed)

    await correct_profile(ctx, ana.id, {"name": "Ana"})
    assert (await stored(ctx, brand)).city == City("BCN", "Barcelona")
    await correct_profile(ctx, ana.id, {"city": City.from_text("Badalona")})
    assert (await stored(ctx, brand)).city == City("Badalona", "Badalona")
    assert (await stored(ctx, own_city)).city == City("Valencia", "Valencia")
    assert (await stored(ctx, confirmed)).city == City("BCN", "Barcelona")

    events = await ctx.session.scalars(
        select(EventRecord).where(EventRecord.type == "CreatorProfileCorrected")
    )
    assert sorted(e.details["fields"] for e in events) == [["city"], ["name"]]


async def test_a_confirmed_brand_is_read_only(ctx: Context, brand: Brand) -> None:
    brand.status = BrandStatus.CONFIRMED
    await BrandRepository(ctx.session).save(brand)
    with pytest.raises(DomainError) as error:
        await save(ctx, brand, FUSION)
    assert error.value.code == "brand_confirmed"
