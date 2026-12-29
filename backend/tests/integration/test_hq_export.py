"""HQ exports brands to a spreadsheet (task 6.6, FR-30, C10 and scenario 7)."""

import csv
import io
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from melio.kernel.clock import FixedClock
from melio.modules.analytics.application import brands as listing
from tests.integration.test_hq_brands import BRANDS, start
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.integration.test_studio_profile import PROFILE

EXPORT = f"{BRANDS}/export"
ANSWERS = {"follower_range": "50k_to_100k", "main_audience": {"city": "Madrid"}}
CONCEPT = {
    "language": "es",
    "main_cuisine": "other",
    "main_cuisine_description": "Peruvian",
    "secondary_cuisine": "Mexican",
    "food_format": "tacos and burritos",
    "summary": "Tacos peruanos; con humor",
    "city": "bcn",
}
DRAFT = {
    "name": "=Opa Güey",
    "story": "Two grandmothers.\n\nOne taco.",
    "colors": [{"hex": "#FF6600", "name": "Orange"}, {"hex": "#000000"}],
    "positioning": "Fun, quick",
    "equipment": [{"value": "fryer"}, {"value": "other", "description": "Smoker"}],
    "techniques": ["frying", "smoking"],
    "complexity": {"level": "low", "reason": "Few steps"},
    "stated": ["name"],
    "add_dishes": [
        {"name": "Taco", "main_ingredients": ["pork", "corn"], "price": 12, "stated": ["name"]},
        {"name": "Bowl", "price": 10.5},
        {"name": "Fries"},
    ],
}


async def export(client: httpx.AsyncClient, **params: Any) -> list[dict[str, str]]:
    """The rows as a spreadsheet reads them."""
    response = await client.get(EXPORT, headers=HQ, params=params)
    assert response.status_code == 200, response.text
    text = io.StringIO(response.content.decode("utf-8-sig"), newline="")
    return list(csv.DictReader(text, delimiter=";", strict=True))


async def whole_brand(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> str:
    conversation = await start(client, ana)
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT),
        ("save_brand_draft", DRAFT),
        ("save_recipe", {"name": "Taco", "source": "message", "dish": "Taco"}),
        ("set_desired_earnings", {"amount": 1.5}),
        ("set_desired_earnings", {"amount": 2, "dish": "Bowl"}),
    )  # fmt: skip
    brand_id: str = conversation["brand"]["id"]
    return brand_id


async def test_one_row_per_brand(
    app: FastAPI, client: httpx.AsyncClient, clock: FixedClock
) -> None:
    ana = await new_creator(client, internal=True)
    await client.patch(PROFILE, headers=ana, json=ANSWERS)
    brand_id = await whole_brand(app, client, ana)
    [row] = await export(client)
    now = f"{clock.now():%Y-%m-%d %H:%M:%S}"
    assert row == {
        "Brand ID": brand_id,
        "Brand": "'=Opa Güey",  # never a formula
        "Status": "draft",
        "Created (UTC)": now,
        "Main cuisine": "other: Peruvian",
        "Secondary cuisine": "Mexican",
        "Food format": "tacos and burritos",
        "City": "Barcelona",
        "Market": "barcelona",
        "Creator email": "ana@example.com",
        "Social platform": "tiktok",
        "Social account": "ana",
        "Internal tester": "yes",
        "Creator name": "",
        "Follower range": "50k_to_100k",
        "Main audience city": "Madrid",
        "Conversation started (UTC)": now,
        "Concept accepted (UTC)": "",
        "Summary": "Tacos peruanos; con humor",
        "Dishes": "3",
        "Average indicative price, VAT included (€)": "11,25",
        "Desired earnings for the menu: answer": "amount",
        "Desired earnings per dish sold, not agreed (€)": "1,50",
        "Equipment": "fryer, other: Smoker",
        "Techniques": "frying, smoking",
        "Complexity": "low",
        "Complexity reason": "Few steps",
        "Target customer": "",
        "Positioning": "Fun, quick",
        "Value proposition": "",
        "Story": "Two grandmothers.\n\nOne taco.",
        "Tone of voice": "",
        "Colors": "Orange #FF6600, #000000",
        "Typography": "",
        "Logo idea": "",
        "Packaging idea": "",
        "Logo chosen": "no",
        "Estimated by the assistant": "story, colors, positioning, equipment, techniques, "
        "complexity",
    }


async def test_one_row_per_dish_with_its_desired_earnings(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """Scenario 7: €1.50 for the menu and €2 for one dish."""
    ana = await new_creator(client)
    brand_id = await whole_brand(app, client, ana)
    await start(client, ana)  # without dishes, so without rows
    taco, bowl, fries = await export(client, level="dish")
    assert {row["Brand ID"] for row in (taco, bowl, fries)} == {brand_id}
    assert (taco["Brand"], taco["City"], taco["Creator email"]) == (
        "'=Opa Güey", "Barcelona", "ana@example.com",
    )  # fmt: skip
    dish = dict(list(taco.items())[13:])
    assert dish == {
        "Position on the menu": "1",
        "Dish": "Taco",
        "Description": "",
        "Main ingredients": "pork, corn",
        "Indicative price, VAT included (€)": "12,00",
        "Desired earnings: answer": "amount",
        "Desired earnings per dish sold, not agreed (€)": "1,50",
        "Own amount for this dish": "no",
        "Desired earnings (% of the price)": "12,5",
        "Recipe": "yes",
        "Estimated by the assistant": "main_ingredients, price",
    }
    earnings = "Desired earnings per dish sold, not agreed (€)"
    assert [row[earnings] for row in (taco, bowl, fries)] == ["1,50", "2,00", "1,50"]
    assert (bowl["Own amount for this dish"], bowl["Recipe"]) == ("yes", "no")
    unpriced = ("Indicative price, VAT included (€)", "Desired earnings (% of the price)")
    assert [fries[column] for column in unpriced] == ["", ""]


@pytest.mark.parametrize(
    ("actions", "for_the_menu", "for_the_dish"),
    [
        ([], ("not_asked", ""), ("not_asked", "")),
        ([{"not_sure": True}], ("not_sure", ""), ("not_sure", "")),
        ([{"amount": 0}], ("amount", "0,00"), ("amount", "0,00")),
        ([{"amount": 2, "dish": "Taco"}], ("not_asked", ""), ("amount", "2,00")),
    ],
)
async def test_every_answer_about_earnings_is_told_apart(
    app: FastAPI,
    client: httpx.AsyncClient,
    actions: list[dict[str, Any]],
    for_the_menu: tuple[str, str],
    for_the_dish: tuple[str, str],
) -> None:
    ana = await new_creator(client)
    await act(
        app, client, ana, await start(client, ana),
        ("save_brand_draft", {"add_dishes": [{"name": "Taco", "price": 12}]}),
        *(("set_desired_earnings", action) for action in actions),
    )  # fmt: skip
    amount = "Desired earnings per dish sold, not agreed (€)"
    [brand], [dish] = await export(client), await export(client, level="dish")
    assert (brand["Desired earnings for the menu: answer"], brand[amount]) == for_the_menu
    assert (dish["Desired earnings: answer"], dish[amount]) == for_the_dish


async def test_the_same_filters_as_the_list(app: FastAPI, client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    brand_id = await whole_brand(app, client, ana)
    empty = (await start(client, ana))["brand"]["id"]
    assert [row["Brand ID"] for row in await export(client)] == [empty, brand_id]  # newest first
    mexican = {"cuisine": "Mexican", "equipment": ["wok", "fryer"]}
    assert [row["Brand ID"] for row in await export(client, **mexican)] == [brand_id]
    assert len(await export(client, level="dish", **mexican)) == 3
    for level in ("brand", "dish"):
        assert await export(client, level=level, cuisine="Thai") == []

    for wrong in ({"cuisin": "Thai"}, {"level": "recipe"}, {"limit": 5}):
        response = await client.get(EXPORT, headers=HQ, params=wrong)
        assert (response.status_code, response.json()["code"]) == (422, "invalid_request")


async def test_every_brand_and_not_only_a_page(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await new_creator(client)
    started = [(await start(client, ana))["brand"]["id"] for _ in range(5)]
    whole_list = listing.list_brands
    asked: list[UUID | None] = []

    async def two_at_a_time(*args: Any, limit: int, before: UUID | None) -> Any:
        asked.append(before)
        return await whole_list(*args, limit=2, before=before)

    monkeypatch.setattr(listing, "list_brands", two_at_a_time)
    assert [row["Brand ID"] for row in await export(client)] == started[::-1]
    assert len(asked) == 3


async def test_the_file(client: httpx.AsyncClient, clock: FixedClock) -> None:
    day = f"{clock.now():%Y-%m-%d}"
    for level in ("brand", "dish"):
        response = await client.get(EXPORT, headers=HQ, params={"level": level})
        assert response.headers["content-type"] == "text/csv; charset=utf-8"
        name = f"melio-{level}-export-{day}.csv"
        assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
        assert response.content.count(b"\r\n") == 1  # without brands, only the header


async def test_creators_cannot_export(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    assert (await client.get(EXPORT, headers=ana)).status_code == 401
