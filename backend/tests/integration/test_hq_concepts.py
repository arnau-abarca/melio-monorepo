"""HQ counts the concepts by cuisine and city, and by food format (task 6.10, FR-31)."""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import HQ, new_creator

SUMMARY = "/v1/hq/concepts/summary"


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)  # from Vic


async def summary(client: httpx.AsyncClient) -> Any:
    response = await client.get(SUMMARY, headers=HQ)
    assert response.status_code == 200
    return response.json()


def cuisines(found: Any) -> list[tuple[list[str], str | None, int]]:
    return [(g["cuisines"], g["city"], g["concepts"]) for g in found["by_cuisine_and_city"]]


def formats(found: Any) -> list[tuple[str | None, int]]:
    return [(g["food_format"], g["concepts"]) for g in found["by_food_format"]]


async def test_a_fusion_is_counted_once(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    concepts: list[dict[str, Any]] = [
        {"main_cuisine": "Greek", "secondary_cuisine": "Mexican", "city": "bcn"},
        {"main_cuisine": "Mexican", "secondary_cuisine": "Greek", "city": "Barcelona, Spain"},
        {"main_cuisine": "Greek", "city": "barcelona", "food_format": "bowls"},
        {"main_cuisine": "Greek"},
    ]
    for concept in concepts:
        action = ("save_restaurant_concept", {"language": "en", **concept})
        await act(app, client, ana, await start(client, ana), action)
    found = await summary(client)
    assert found["total"] == 4
    assert cuisines(found) == [
        (["Mexican", "Greek"], "Barcelona", 2),  # and not under Greek nor under Mexican
        (["Greek"], "Barcelona", 1),
        (["Greek"], "Vic", 1),
    ]
    assert formats(found) == [(None, 3), ("bowls", 1)]


async def test_unfinished_and_confirmed_ones_count(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    confirmed = await ready_to_confirm(app, client, ana)  # Greek tacos
    assert (await confirm(client, ana, confirmed["brand"]["id"])).status_code == 200
    only_the_cuisine = {"language": "en", "main_cuisine": "Greek"}
    only_the_format = {"language": "en", "food_format": "tacos and burritos"}
    for concept in (only_the_cuisine, only_the_format):
        conversation = await start(client, ana)
        await act(app, client, ana, conversation, ("save_restaurant_concept", concept))
    await start(client, ana)  # nothing is known of this one
    found = await summary(client)
    assert found["total"] == 3
    assert cuisines(found) == [(["Greek"], "Vic", 2), ([], "Vic", 1)]
    assert formats(found) == [("tacos and burritos", 2), (None, 1)]


async def test_a_change_of_mind_moves_the_concept(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    conversation = await start(client, ana)
    for cuisine in ("Greek", "Thai"):
        concept = {"language": "en", "main_cuisine": cuisine}
        await act(app, client, ana, conversation, ("save_restaurant_concept", concept))
    assert cuisines(await summary(client)) == [(["Thai"], "Vic", 1)]


async def test_no_concepts_yet(client: httpx.AsyncClient, ana: dict[str, str]) -> None:
    await start(client, ana)
    assert await summary(client) == {"total": 0, "by_cuisine_and_city": [], "by_food_format": []}


async def test_creators_cannot_see_it(client: httpx.AsyncClient, ana: dict[str, str]) -> None:
    assert (await client.get(SUMMARY, headers=ana)).status_code == 401
