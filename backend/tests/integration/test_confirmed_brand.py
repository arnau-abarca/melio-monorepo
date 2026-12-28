"""A confirmed brand cannot be changed in any way (task 6.2, FR-28)."""

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import FakeLlmProvider
from melio.modules.ai import ActionResults, ImageError
from melio.modules.ai.application.actions import brand_builder_actions
from melio.modules.ai.domain.images import ImageStatus
from tests.integration.test_accept_concept import accept
from tests.integration.test_choose_logo import choose, upload
from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_first_images import jobs_of
from tests.integration.test_make_images import make
from tests.integration.test_retry_image import retry
from tests.integration.test_see_images import told
from tests.integration.test_studio_brands import CONCEPT, act, get
from tests.integration.test_studio_conversations import new_creator
from tests.integration.test_studio_profile import PROFILE

# Correct ones, and then others that are also wrong: even so, the agent learns that the brand
# is confirmed, and does not try to correct the rest.
ACTIONS: list[tuple[str, dict[str, Any]]] = [
    ("save_restaurant_concept", CONCEPT | {"summary": "Something else."}),
    ("save_brand_draft", {"name": "Another"}),
    ("save_brand_draft", {"remove_dishes": ["Dish 0"]}),
    ("set_desired_earnings", {"amount": 2}),
    ("set_desired_earnings", {"amount": 2, "dish": "Dish 0"}),
    ("save_recipe", {"name": "Tacos", "source": "message"}),
    ("request_image", {"kind": "main"}),
    ("save_restaurant_concept", CONCEPT | {"secondary_cuisine": "Greek"}),
    ("save_brand_draft", {"logo": {"source": "generated", "number": 9}}),
    ("save_brand_draft", {"remove_dishes": ["Pizza"]}),
    ("set_desired_earnings", {"amount": 2, "dish": "Pizza"}),
    ("save_recipe", {"name": "Tacos", "source": "file", "file_number": 9}),
    ("request_image", {"kind": "dish", "dish": "Pizza"}),
]


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    """Its brand is confirmed. The first image failed, and the others are ready."""
    images: FakeImageGenerator = app.state.images
    images.prepare(ImageError("Try again later"))
    conversation = await ready_to_confirm(app, client, ana)
    await make(app)
    assert (await confirm(client, ana, conversation["brand"]["id"])).status_code == 200
    return conversation


async def everything(client: httpx.AsyncClient, creator: dict[str, str], conversation: Any) -> Any:
    """The brand with its images, and its versions."""
    brand_id = conversation["brand"]["id"]
    return [await get(client, creator, path) for path in (brand_id, f"{brand_id}/versions")]


def test_every_action_of_the_agent_is_tried() -> None:
    assert {name for name, _ in ACTIONS} == {a.name for a in brand_builder_actions.definitions}


@pytest.mark.parametrize("action", ACTIONS, ids=lambda action: f"{action[0]}-{[*action[1]][-1]}")
async def test_the_agent_cannot_change_it(
    app: FastAPI,
    client: httpx.AsyncClient,
    ana: dict[str, str],
    conversation: Any,
    action: tuple[str, dict[str, Any]],
) -> None:
    before = await everything(client, ana, conversation)
    await act(app, client, ana, conversation, action)
    llm: FakeLlmProvider = app.state.llm
    results = llm.requests[-1].history[-1]
    assert isinstance(results, ActionResults)
    [result] = results.results
    assert result.is_error
    assert json.loads(result.content) == {
        "saved": False,
        "code": "brand_confirmed",
        "message": "A confirmed brand cannot be changed",
        "details": {},
    }
    assert await everything(client, ana, conversation) == before


async def test_the_agent_is_told_that_it_is_confirmed(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    conversation = await ready_to_confirm(app, client, ana)
    note = await told(app, client, ana, conversation)
    assert (note["brand_confirmed"], note["still_missing"]["confirmation"]) == (False, {})
    assert (await confirm(client, ana, conversation["brand"]["id"])).status_code == 200
    assert (await told(app, client, ana, conversation))["brand_confirmed"] is True


async def test_the_creator_cannot_change_the_logo(
    client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    before = await everything(client, ana, conversation)
    response = await choose(client, ana, conversation, await upload(client, ana, conversation))
    assert (response.status_code, response.json()["code"]) == (409, "brand_confirmed")
    assert await everything(client, ana, conversation) == before


async def test_the_creator_cannot_retry_an_image(
    client: httpx.AsyncClient, database: Database, ana: dict[str, str], conversation: Any
) -> None:
    before = await everything(client, ana, conversation)
    brand_id = conversation["brand"]["id"]
    failed = (await jobs_of(database, brand_id))[0]
    assert failed.status is ImageStatus.FAILED
    response = await retry(client, ana, brand_id, failed.id)
    assert (response.status_code, response.json()["code"]) == (409, "brand_confirmed")
    assert await everything(client, ana, conversation) == before


async def test_the_creator_cannot_accept_the_concept_again(
    client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    before = await everything(client, ana, conversation)
    response = await accept(client, ana, conversation["brand"]["id"])
    assert (response.status_code, response.json()["code"]) == (409, "brand_confirmed")
    assert await everything(client, ana, conversation) == before


async def test_a_new_city_in_the_profile_does_not_change_it(
    client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    before = await everything(client, ana, conversation)
    assert before[0]["city"]["standard"] == "Vic"  # from the profile
    response = await client.patch(PROFILE, headers=ana, json={"city": "Madrid"})
    assert response.json()["city"]["standard"] == "Madrid"
    assert await everything(client, ana, conversation) == before
