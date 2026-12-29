"""HQ filters the list of brands (task 6.4, FR-30)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.kernel.cities import City
from melio.modules.brands.domain.brand import Brand, BrandStatus
from melio.modules.brands.domain.catalog import Choice, Cuisine, Equipment, FoodFormat
from melio.modules.brands.domain.details import Complexity, ComplexityLevel, Production
from melio.modules.brands.domain.filters import BrandFilters, Range
from melio.modules.brands.domain.menu import DesiredEarnings, Dish, average_price
from melio.modules.brands.infrastructure.repository import BrandRepository
from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_hq_brands import BRANDS, start
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.unit.test_brand_details import estimated, said
from tests.unit.test_menu import euros

NOON = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def needs(*equipment: Choice[Equipment]) -> Production:
    return Production(equipment=estimated(equipment))


def hard(level: ComplexityLevel) -> Production:
    return Production(complexity=estimated(Complexity(level, "Because")))


def menu(*dishes: tuple[int | None, int | None]) -> tuple[Dish, ...]:
    """The price and the own earnings of each dish, in cents."""
    return tuple(
        Dish(
            id=uuid7(),
            name=said(f"Dish {number}"),
            price=estimated(euros(price)) if price is not None else None,
            own_earnings=euros(earnings) if earnings is not None else None,
        )
        for number, (price, earnings) in enumerate(dishes)
    )


async def add(database: Database, **brands: dict[str, Any]) -> dict[str, UUID]:
    ids = {name: uuid7() for name in brands}
    async with database.transaction() as session:
        for name, fields in brands.items():
            brand = Brand(**({"id": ids[name], "creator_id": uuid7(), "created_at": NOON} | fields))
            await BrandRepository(session).add(brand)
    return ids


async def found(database: Database, ids: dict[str, UUID], **filters: Any) -> Sequence[str]:
    """The names of the brands, oldest first."""
    async with database.transaction() as session:
        brands = await BrandRepository(session).list_newest_first(
            limit=100, filters=BrandFilters(**filters)
        )
    names = {id: name for name, id in ids.items()}
    return [names[brand.id] for brand in reversed(brands)]


async def test_by_city(database: Database) -> None:
    ids = await add(
        database,
        barcelona={"city": City.from_text("bcn")},
        vic={"city": City.from_text("Vic")},
        unknown={},
    )
    assert await found(database, ids, city=City.from_text("Barcelona, Spain")) == ["barcelona"]
    assert await found(database, ids, city=City.from_text("VIC")) == ["vic"]
    assert await found(database, ids) == ["barcelona", "vic", "unknown"]


async def test_by_main_or_secondary_cuisine(database: Database) -> None:
    greek, mexican = Choice(Cuisine.GREEK), Choice(Cuisine.MEXICAN)
    ids = await add(
        database,
        fusion={"main_cuisine": greek, "secondary_cuisine": mexican},
        mexican={"main_cuisine": mexican},
        greek={"main_cuisine": greek},
        unknown={},
    )
    assert await found(database, ids, cuisine=Cuisine.MEXICAN) == ["fusion", "mexican"]
    assert await found(database, ids, cuisine=Cuisine.GREEK) == ["fusion", "greek"]


async def test_by_food_format(database: Database) -> None:
    ids = await add(
        database,
        pizza={"food_format": Choice(FoodFormat.PIZZA)},
        bowls={"food_format": Choice(FoodFormat.BOWLS)},
        unknown={},
    )
    assert await found(database, ids, food_format=FoodFormat.PIZZA) == ["pizza"]


async def test_by_any_of_the_equipment(database: Database) -> None:
    ids = await add(
        database,
        oven={"production": needs(Choice(Equipment.OVEN), Choice(Equipment.FRYER))},
        pizza={"production": needs(Choice(Equipment.PIZZA_OVEN))},
        # What a creator writes is never taken for a value.
        tricky={"production": needs(Choice(Equipment.OTHER, '"value": "oven" 100%'))},
        unknown={},
    )
    assert await found(database, ids, equipment=(Equipment.OVEN,)) == ["oven"]
    either = (Equipment.PIZZA_OVEN, Equipment.FRYER)
    assert await found(database, ids, equipment=either) == ["oven", "pizza"]
    assert await found(database, ids, equipment=(Equipment.OTHER,)) == ["tricky"]


async def test_by_average_dish_price(database: Database) -> None:
    dishes = {
        "ten": menu((1000, None)),
        "half": menu((1000, None), (1001, None), (None, None)),  # 10.005 is shown as 10.01
        "third": menu((1000, None), (1000, None), (1001, None)),  # 10.0033 is shown as 10.00
        "twenty": menu((1500, None), (2500, None)),
        "unpriced": menu((None, None)),
        "empty": (),
    }
    ids = await add(database, **{name: {"dishes": found} for name, found in dishes.items()})
    averages = {name: average_price(found) for name, found in dishes.items()}
    for lowest, highest in [
        (None, 1000), (1000, 1000), (1001, 1001), (1001, None), (999, 1001), (2000, 2000),
        (0, None), (2001, None), (None, 999),
    ]:  # fmt: skip
        shown = [
            name for name, average in averages.items()
            if average is not None
            and (lowest is None or average.amount_minor >= lowest)
            and (highest is None or average.amount_minor <= highest)
        ]  # fmt: skip
        wanted = Range(lowest=lowest, highest=highest)
        assert await found(database, ids, average_price=wanted) == shown


@pytest.fixture
async def earnings(database: Database) -> dict[str, UUID]:
    amount, not_sure = DesiredEarnings(euros(150)), DesiredEarnings(None)
    return await add(
        database,
        menu={"desired_earnings": amount},
        both={"desired_earnings": amount, "dishes": menu((None, None), (None, 300))},
        nothing={"desired_earnings": DesiredEarnings(euros(0))},
        not_sure={"desired_earnings": not_sure},
        not_sure_but_one={"desired_earnings": not_sure, "dishes": menu((None, 300))},
        only_dishes={"dishes": menu((None, 200))},
        not_asked={"dishes": menu((1000, None))},
    )


async def test_by_desired_earnings(database: Database, earnings: dict[str, UUID]) -> None:
    async def between(lowest: int | None, highest: int | None) -> Sequence[str]:
        return await found(database, earnings, earnings=Range(lowest=lowest, highest=highest))

    assert await between(150, 150) == ["menu", "both"]
    assert await between(200, None) == ["both", "not_sure_but_one", "only_dishes"]
    # €1.50 and €3 do not make €2.
    assert await between(200, 250) == ["only_dishes"]
    assert await between(None, 100) == ["nothing"]


async def test_by_the_answer_about_earnings(database: Database, earnings: dict[str, UUID]) -> None:
    assert await found(database, earnings, earnings_answer="amount") == [
        "menu", "both", "nothing", "not_sure_but_one", "only_dishes",
    ]  # fmt: skip
    not_sure = ["not_sure", "not_sure_but_one"]
    assert await found(database, earnings, earnings_answer="not_sure") == not_sure
    assert await found(database, earnings, earnings_answer="not_asked") == ["not_asked"]


async def test_by_complexity(database: Database) -> None:
    ids = await add(
        database,
        low={"production": hard(ComplexityLevel.LOW)},
        high={"production": hard(ComplexityLevel.HIGH)},
        unknown={},
    )
    assert await found(database, ids, complexity=ComplexityLevel.HIGH) == ["high"]


async def test_by_status(database: Database) -> None:
    ids = await add(database, draft={}, confirmed={"status": BrandStatus.CONFIRMED})
    assert await found(database, ids, status=BrandStatus.CONFIRMED) == ["confirmed"]
    assert await found(database, ids, status=BrandStatus.DRAFT) == ["draft"]


async def test_by_date_with_both_days_included(database: Database) -> None:
    ids = await add(
        database,
        before={"created_at": datetime(2026, 12, 23, 23, 59, 59, 999999, tzinfo=UTC)},
        first={"created_at": datetime(2026, 12, 24, tzinfo=UTC)},
        last={"created_at": datetime(2026, 12, 25, 23, 59, 59, 999999, tzinfo=UTC)},
        after={"created_at": datetime(2026, 12, 26, tzinfo=UTC)},
    )
    day, next_day = NOON.date(), datetime(2026, 12, 25, tzinfo=UTC).date()
    both = Range(lowest=day, highest=next_day)
    assert await found(database, ids, created=both) == ["first", "last"]
    assert await found(database, ids, created=Range(lowest=next_day)) == ["last", "after"]
    assert await found(database, ids, created=Range(highest=day)) == ["before", "first"]


async def listed(client: httpx.AsyncClient, **params: Any) -> Any:
    response = await client.get(BRANDS, headers=HQ, params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def test_all_the_filters_together(app: FastAPI, client: httpx.AsyncClient) -> None:
    """In a real request, with a brand made in a conversation."""
    ana = await new_creator(client)
    conversation = await start(client, ana)
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", {
            "language": "es", "main_cuisine": "Greek", "secondary_cuisine": "Mexican",
            "food_format": "tacos and burritos", "city": "bcn",
        }),
        ("save_brand_draft", {
            "equipment": [{"value": "rice cooker"}],
            "complexity": {"level": "low", "reason": "Few steps"},
            "add_dishes": [{"name": "Taco", "price": 12}, {"name": "Bowl", "price": 13}],
        }),
        ("set_desired_earnings", {"amount": 1.5}),
    )  # fmt: skip
    await start(client, ana)  # another one, still empty
    day = app.state.clock.now().date().isoformat()
    filters = {
        "city": "Barcelona", "cuisine": "Mexican", "food_format": "tacos and burritos",
        "equipment": ["wok", "rice cooker"], "average_price_from": 1250, "average_price_to": 1250,
        "desired_earnings_from": 100, "desired_earnings_to": 200,
        "desired_earnings_answer": "amount", "complexity": "low", "status": "draft",
        "created_from": day, "created_to": day,
    }  # fmt: skip
    [brand] = (await listed(client, **filters))["items"]
    assert brand["id"] == conversation["brand"]["id"]
    other = {
        "city": "Madrid", "cuisine": "Thai", "food_format": "pizza", "equipment": ["wok"],
        "average_price_from": 1251, "average_price_to": 1249, "desired_earnings_from": 151,
        "desired_earnings_to": 149, "desired_earnings_answer": "not_sure", "complexity": "high",
        "status": "confirmed", "created_from": "2099-01-01", "created_to": "2020-01-01",
    }  # fmt: skip
    assert other.keys() == filters.keys()
    for name, value in other.items():  # each one counts, by itself
        assert (await listed(client, **{name: value}))["items"] == []


async def test_a_brand_confirmed_by_its_creator(app: FastAPI, client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    brand_id = (await ready_to_confirm(app, client, ana))["brand"]["id"]
    assert (await listed(client, status="confirmed"))["items"] == []
    await confirm(client, ana, brand_id)
    assert [b["id"] for b in (await listed(client, status="confirmed"))["items"]] == [brand_id]


async def test_pages_keep_the_filter(client: httpx.AsyncClient) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    await client.patch("/v1/studio/profile", headers=eva, json={"city": "Girona"})
    mine = [(await start(client, c))["brand"]["id"] for c in (ana, eva, ana, eva, ana)][::2]
    first = await listed(client, city="Vic", limit=2)
    last = await listed(client, city="Vic", limit=2, before=first["next_before"])
    assert [b["id"] for b in first["items"] + last["items"]] == mine[::-1]
    assert last["next_before"] is None


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"cuisine": "Klingon"}, "invalid_request"),
        ({"cuisin": "Greek"}, "invalid_request"),  # a typing mistake does not list everything
        ({"average_price_from": -1}, "invalid_request"),
        ({"average_price_from": 12.5}, "invalid_request"),
        ({"desired_earnings_to": 10**30}, "invalid_request"),
        ({"created_from": "yesterday"}, "invalid_request"),
        ({"city": "..."}, "invalid_city"),
        ({"average_price_from": 2, "average_price_to": 1}, "range_reversed"),
        ({"desired_earnings_from": 2, "desired_earnings_to": 1}, "range_reversed"),
        ({"created_from": "2026-12-25", "created_to": "2026-12-24"}, "range_reversed"),
    ],
)
async def test_a_wrong_filter_is_refused(
    client: httpx.AsyncClient, params: dict[str, Any], code: str
) -> None:
    response = await client.get(BRANDS, headers=HQ, params=params)
    assert (response.status_code, response.json()["code"]) == (422, code)


async def test_the_latest_possible_date(client: httpx.AsyncClient) -> None:
    assert await listed(client, created_from="0001-01-01", created_to="9999-12-31")
