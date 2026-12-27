"""Creators see their brand and its versions (task 3.11)."""

from typing import Any
from uuid import uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from tests.integration.test_hq_brands import start, write
from tests.integration.test_studio_conversations import new_creator

BRANDS = "/v1/studio/brands"
CONCEPT = {
    "language": "en",
    "main_cuisine": "Greek",
    "food_format": "tacos and burritos",
    "summary": "Greek tacos.",
}
DRAFT = {
    "name": "Opa Güey",
    "colors": [{"hex": "#FF6600", "name": "Orange"}],
    "positioning": "Fun and quick",
    "equipment": [{"value": "fryer"}, {"value": "other", "description": "Smoker"}],
    "complexity": {"level": "low", "reason": "Few steps"},
    "stated": ["name"],
    "add_dishes": [
        {"name": "Gyro taco", "main_ingredients": ["pork"], "price": 12.5, "stated": ["name"]},
        {"name": "Bowl", "price": 10},
        {"name": "Fries"},
    ],
}


def euros(cents: int) -> dict[str, Any]:
    return {"amount_minor": cents, "currency": "EUR"}


async def act(
    app: FastAPI,
    client: httpx.AsyncClient,
    creator: dict[str, str],
    conversation: dict[str, Any],
    *actions: tuple[str, dict[str, Any]],
) -> None:
    """The creator writes and the agent does this."""
    llm: FakeLlmProvider = app.state.llm
    llm.prepare(PreparedReply(actions=actions), PreparedReply(text="Done!"))
    await write(client, creator, conversation, "Go on")


async def get(client: httpx.AsyncClient, creator: dict[str, str], path: str) -> Any:
    response = await client.get(f"{BRANDS}/{path}", headers=creator)
    assert response.status_code == 200
    return response.json()


async def test_a_new_brand(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    brand_id = (await start(client, ana))["brand"]["id"]
    brand = await get(client, ana, brand_id)
    assert (brand["id"], brand["status"], brand["version"]) == (brand_id, "draft", 0)
    assert brand["city"]["standard"] == "Vic"
    assert set(brand["identity"].values()) == {None}
    assert (brand["dishes"], brand["average_dish_price"]) == ([], None)
    assert brand["desired_earnings"] == {"answer": "not_asked", "amount": None}
    to_accept = [item["code"] for item in brand["missing"]["to_accept"]]
    to_confirm = [item["code"] for item in brand["missing"]["to_confirm"]]
    assert to_accept[0] == "main_cuisine"
    assert to_confirm == [*to_accept, "desired_earnings", "logo", "audience"]
    assert await get(client, ana, f"{brand_id}/versions") == {"items": []}


async def test_the_whole_brand(app: FastAPI, client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    conversation = await start(client, ana)
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT),
        ("save_brand_draft", DRAFT),
        ("set_desired_earnings", {"amount": 1.5}),
        ("set_desired_earnings", {"amount": 2, "dish": "Bowl"}),
    )  # fmt: skip
    brand = await get(client, ana, conversation["brand"]["id"])
    assert brand["version"] == 4
    assert brand["main_cuisine"] == {"value": "Greek", "description": None}
    assert brand["identity"] == {
        "name": "Opa Güey",
        "story": None,
        "tone_of_voice": None,
        "colors": [{"hex": "#FF6600", "name": "Orange"}],
        "typography": None,
        "logo_idea": None,
        "packaging_idea": None,
    }
    assert brand["strategy"]["positioning"] == "Fun and quick"
    assert brand["production"] == {
        "equipment": [
            {"value": "fryer", "description": None},
            {"value": "other", "description": "Smoker"},
        ],
        "techniques": None,
        "complexity": {"level": "low", "reason": "Few steps"},
    }
    assert brand["estimated_fields"] == ["colors", "positioning", "equipment", "complexity"]
    assert brand["average_dish_price"] == euros(1125)
    assert brand["desired_earnings"] == {"answer": "amount", "amount": euros(150)}

    taco, bowl, fries = brand["dishes"]
    assert taco == {
        "id": taco["id"],
        "name": "Gyro taco",
        "description": None,
        "main_ingredients": ["pork"],
        "price": euros(1250),
        "price_is_indicative": True,
        "price_includes_vat": True,
        "desired_earnings": euros(150),
        "has_own_earnings": False,
        "earnings_percentage": 12.0,
        "estimated_fields": ["main_ingredients", "price"],
    }
    assert (bowl["desired_earnings"], bowl["has_own_earnings"]) == (euros(200), True)
    assert bowl["earnings_percentage"] == 20.0
    assert (fries["price"], fries["earnings_percentage"]) == (None, None)

    labels = {item["code"]: item["label"] for item in brand["missing"]["to_accept"]}
    assert labels == {
        "identity": "Identity: story, tone of voice, typography",
        "value_proposition": "Value proposition",
        "menu": "Menu: dishes to add: 1, dishes without a price: 1",
    }


async def test_earlier_versions_stay_as_they_were(app: FastAPI, client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    conversation = await start(client, ana)
    earnings = ("set_desired_earnings", {"amount": 1.5})
    await act(app, client, ana, conversation, ("save_brand_draft", DRAFT), earnings)
    change = {"change_dishes": [{"dish": "Gyro taco", "new_name": "Pita", "price": 15}]}
    await act(app, client, ana, conversation, ("save_brand_draft", change))

    brand_id = conversation["brand"]["id"]
    versions = (await get(client, ana, f"{brand_id}/versions"))["items"]
    assert [v["number"] for v in versions] == [3, 2, 1]
    assert {v["changed_by"] for v in versions} == {"agent"}
    assert all(v["created_at"] for v in versions)
    dishes = [v["brand"]["dishes"][0] for v in versions]
    assert [(d["name"], d["price"], d["earnings_percentage"]) for d in dishes] == [
        ("Pita", euros(1500), 10.0),
        ("Gyro taco", euros(1250), 12.0),
        ("Gyro taco", euros(1250), None),
    ]
    assert len({dish["id"] for dish in dishes}) == 1  # the same dish

    now = await get(client, ana, brand_id)
    assert now["version"] == 3
    assert now | versions[0]["brand"] == now


async def test_the_audience_answers_are_no_longer_missing(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    brand_id = (await start(client, ana))["brand"]["id"]
    answers = {"follower_range": "1k_to_5k", "main_audience": {"not_sure": True}}
    response = await client.patch("/v1/studio/profile", headers=ana, json=answers)
    assert response.is_success, response.text
    missing = (await get(client, ana, brand_id))["missing"]["to_confirm"]
    assert "audience" not in [item["code"] for item in missing]


@pytest.mark.parametrize("path", ["", "/versions"])
async def test_another_creators_brand_is_not_found(client: httpx.AsyncClient, path: str) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    brand_id = (await start(client, ana))["brand"]["id"]
    for unknown in (brand_id, uuid7()):
        response = await client.get(f"{BRANDS}/{unknown}{path}", headers=eva)
        assert (response.status_code, response.json()["code"]) == (404, "brand_not_found")
    assert (await client.get(f"{BRANDS}/{brand_id}{path}")).status_code == 401
