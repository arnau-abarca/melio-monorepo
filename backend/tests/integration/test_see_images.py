"""The creator and the agent see how the images are (task 5.13)."""

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.modules.ai import ImageError, SystemNote
from melio.modules.ai.infrastructure.images import ImageJobRepository
from tests.files import image, pdf
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_choose_logo import choose, upload
from tests.integration.test_first_images import jobs_of
from tests.integration.test_hq_brands import write
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import act, get
from tests.integration.test_studio_conversations import new_creator


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    return await complete_brand(app, client, ana)


async def told(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> dict[str, Any]:
    """The note that the agent gets with the creator's next message."""
    llm: FakeLlmProvider = app.state.llm
    llm.prepare(PreparedReply(text="Hello!"))
    await write(client, ana, conversation, "How is it going?")
    notes = [item for item in llm.requests[-1].history if isinstance(item, SystemNote)]
    known: dict[str, Any] = json.loads(notes[-1].text.split("\n", 1)[1])
    return known


async def test_each_status_in_the_view_and_for_the_agent(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    brand_id = conversation["brand"]["id"]
    assert (await get(client, ana, brand_id))["images"] == []
    note = await told(app, client, ana, conversation)
    assert (note["concept_accepted"], note["images"]) == (False, [])

    await accept(client, ana, brand_id)
    images: FakeImageGenerator = app.state.images
    images.prepare(None, ImageError("No", code="image_refused"))
    await make(app, limit=2)
    brand = await get(client, ana, brand_id)
    first, second, third, main, *dishes = brand["images"]
    ready = first["file_id"]
    assert first == {
        "id": first["id"], "kind": "logo", "logo_number": 1, "dish_id": None, "status": "ready",
        "file_id": ready, "download_link": f"/v1/studio/files/{ready}", "error": None,
    }  # fmt: skip
    assert (await client.get(first["download_link"], headers=ana)).status_code == 200
    assert (second["logo_number"], second["status"]) == (2, "failed")
    assert (second["download_link"], second["error"]) == (None, "image_refused")
    assert (third["logo_number"], third["status"], third["file_id"]) == (3, "pending", None)
    assert (main["kind"], main["logo_number"]) == ("main", None)
    assert [d["dish_id"] for d in dishes] == [dish["id"] for dish in brand["dishes"]]

    note = await told(app, client, ana, conversation)
    assert note["concept_accepted"] is True
    assert note["images"] == [
        {"kind": "logo", "number": 1, "status": "ready"},
        {"kind": "logo", "number": 2, "status": "failed"},
        {"kind": "logo", "number": 3, "status": "pending"},
        {"kind": "main", "status": "pending"},
        *({"kind": "dish", "dish": f"Dish {n}", "status": "pending"} for n in range(4)),
    ]
    assert first["id"] not in str(note)
    assert ready not in str(note)


async def test_an_image_being_made_is_pending(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    await accept(client, ana, brand_id)
    job = (await jobs_of(database, brand_id))[0]
    job.start()
    async with database.transaction() as session:
        await ImageJobRepository(session).save(job)
    assert (await get(client, ana, brand_id))["images"][0]["status"] == "pending"


async def test_the_agent_knows_the_chosen_logo(
    app: FastAPI,
    client: httpx.AsyncClient,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    await accept(client, ana, brand_id)
    await make(app)
    assert (await told(app, client, ana, conversation))["chosen_logo"] == "not chosen yet"

    second = (await get(client, ana, brand_id))["images"][1]
    chosen = (await choose(client, ana, conversation, second["file_id"])).json()
    assert (chosen["logo_file_id"], len(chosen["images"])) == (second["file_id"], 8)
    note = await told(app, client, ana, conversation)
    assert note["chosen_logo"] == "made by Melio, number 2"

    await upload(client, ana, conversation, pdf("Menu"))
    await choose(client, ana, conversation, await upload(client, ana, conversation, image()))
    note = await told(app, client, ana, conversation)
    assert note["chosen_logo"] == "the creator's own, file 2"

    other = await complete_brand(app, client, ana)
    await choose(client, ana, conversation, await upload(client, ana, other))
    note = await told(app, client, ana, conversation)
    assert note["chosen_logo"] == "the creator's own"


async def test_images_of_a_removed_dish(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], conversation: Any
) -> None:
    """The creator keeps them, and the agent does not hear about a dish that is gone."""
    brand_id = conversation["brand"]["id"]
    await accept(client, ana, brand_id)
    await make(app)
    removed = ("save_brand_draft", {"remove_dishes": ["Dish 0"]})
    await act(app, client, ana, conversation, removed)
    assert len((await get(client, ana, brand_id))["images"]) == 8
    note = await told(app, client, ana, conversation)
    assert [i["dish"] for i in note["images"] if "dish" in i] == ["Dish 1", "Dish 2", "Dish 3"]
