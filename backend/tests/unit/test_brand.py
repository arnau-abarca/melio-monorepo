"""The brand and its restaurant concept (task 2.2)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from melio.kernel.cities import City, Market
from melio.kernel.errors import ConflictError, ValidationFailedError
from melio.modules.brands.domain.brand import Brand, BrandStatus, ConceptUpdate
from melio.modules.brands.domain.catalog import Choice, Cuisine, FoodFormat

GREEK = Choice(Cuisine.GREEK)
MEXICAN = Choice(Cuisine.MEXICAN)
TACOS = Choice(FoodFormat.TACOS_AND_BURRITOS)
WORDS = "a Greek-Mexican place with funny branding"


def make(profile_city: str | None = None) -> Brand:
    city = City.from_text(profile_city) if profile_city else None
    now = datetime(2026, 12, 24, tzinfo=UTC)
    return Brand.create(id=uuid7(), creator_id=uuid7(), profile_city=city, now=now)


def test_a_new_brand_is_an_empty_draft() -> None:
    brand = make()
    assert brand.status is BrandStatus.DRAFT
    assert (brand.main_cuisine, brand.food_format, brand.summary) == (None, None, None)
    assert brand.original_words == ()
    assert (brand.city, brand.market) == (None, None)


def test_a_fusion() -> None:
    brand = make()
    changed = brand.update_concept(
        ConceptUpdate(
            original_words=WORDS, main_cuisine=GREEK, secondary_cuisine=MEXICAN,
            food_format=TACOS, summary=" Greek tacos  with a sense of humour. ",
        )
    )  # fmt: skip
    assert changed
    assert brand.is_fusion
    assert (brand.main_cuisine, brand.secondary_cuisine) == (GREEK, MEXICAN)
    assert brand.summary == "Greek tacos with a sense of humour."
    assert brand.original_words == (WORDS,)


def test_the_secondary_cuisine_cannot_repeat_the_main_one() -> None:
    brand = make()
    with pytest.raises(ValidationFailedError) as error:
        brand.update_concept(
            ConceptUpdate(original_words=WORDS, main_cuisine=GREEK, secondary_cuisine=GREEK)
        )
    assert error.value.code == "cuisine_repeated"
    assert brand == make_like(brand)


def make_like(brand: Brand) -> Brand:
    """The same brand with nothing filled in."""
    return Brand.create(
        id=brand.id, creator_id=brand.creator_id, profile_city=None, now=brand.created_at
    )


def test_two_different_other_cuisines_can_be_a_fusion() -> None:
    peruvian = Choice(Cuisine.OTHER, "Peruvian")
    ethiopian = Choice(Cuisine.OTHER, "Ethiopian")
    brand = make()
    brand.update_concept(
        ConceptUpdate(original_words=WORDS, main_cuisine=peruvian, secondary_cuisine=ethiopian)
    )
    assert brand.is_fusion
    with pytest.raises(ValidationFailedError):
        again = Choice(Cuisine.OTHER, "PERUVIAN")
        brand.update_concept(ConceptUpdate(original_words=WORDS, secondary_cuisine=again))


def test_changing_direction_keeps_every_word() -> None:
    brand = make()
    brand.update_concept(
        ConceptUpdate(
            original_words=WORDS, main_cuisine=GREEK, secondary_cuisine=MEXICAN, food_format=TACOS
        )
    )
    italian = Choice(Cuisine.ITALIAN)
    assert brand.update_concept(ConceptUpdate(original_words="only Italian", main_cuisine=italian))
    assert brand.main_cuisine == italian
    assert not brand.is_fusion
    assert brand.food_format == TACOS  # not mentioned, so not changed
    assert brand.original_words == (WORDS, "only Italian")


def test_the_format_can_be_known_before_the_cuisine() -> None:
    brand = make()
    assert brand.update_concept(ConceptUpdate(original_words="tacos!", food_format=TACOS))
    assert brand.main_cuisine is None
    assert not brand.update_concept(ConceptUpdate(original_words="tacos!", summary="Tacos."))
    assert brand.original_words == ("tacos!",)


@pytest.mark.parametrize(
    ("update", "code"),
    [
        (ConceptUpdate(original_words="  ", main_cuisine=GREEK), "original_words_required"),
        (ConceptUpdate(original_words="food"), "concept_unknown"),
        (ConceptUpdate(original_words="x", secondary_cuisine=GREEK), "main_cuisine_required"),
        (
            ConceptUpdate(original_words="x", main_cuisine=GREEK, summary="x" * 301),
            "summary_too_long",
        ),
    ],
)
def test_wrong_updates_change_nothing(update: ConceptUpdate, code: str) -> None:
    brand = make()
    with pytest.raises(ValidationFailedError) as error:
        brand.update_concept(update)
    assert error.value.code == code
    assert brand == make_like(brand)


def test_the_profile_city_is_used_when_the_brand_has_none() -> None:
    brand = make(profile_city="BCN")
    brand.update_concept(ConceptUpdate(original_words=WORDS, main_cuisine=GREEK))
    assert brand.city == City("BCN", "Barcelona")
    assert brand.market is Market.BARCELONA
    brand.follow_profile_city(City.from_text("Badalona"))
    assert brand.city == City("Badalona", "Badalona")
    assert brand.market is Market.OTHER


def test_the_city_given_for_the_brand_wins() -> None:
    brand = make(profile_city="BCN")
    valencia = City.from_text("Valencia")
    brand.update_concept(ConceptUpdate(original_words=WORDS, main_cuisine=GREEK, city=valencia))
    brand.follow_profile_city(City.from_text("Madrid"))
    assert brand.city == valencia
    assert brand.market is Market.OTHER


def test_a_confirmed_brand_cannot_be_changed() -> None:
    brand = make(profile_city="BCN")
    brand.status = BrandStatus.CONFIRMED
    with pytest.raises(ConflictError):
        brand.update_concept(ConceptUpdate(original_words=WORDS, main_cuisine=GREEK))
    brand.follow_profile_city(City.from_text("Madrid"))
    assert brand.market is Market.BARCELONA


def test_accepting_the_concept() -> None:
    brand, now = make(), datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    brand.accept_concept(now)
    brand.accept_concept(now + timedelta(days=1))
    assert brand.concept_accepted_at == now  # the first date is kept
    brand.status = BrandStatus.CONFIRMED
    with pytest.raises(ConflictError):
        brand.accept_concept(now)
