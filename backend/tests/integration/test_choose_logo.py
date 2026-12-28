"""The logo of a brand: one that Melio made or the creator's own (task 5.12, C8 and FR-24)."""

import json
from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import FakeLlmProvider
from melio.modules.ai import ActionResults, ImageError
from melio.modules.ai.domain.images import ImageKind
from melio.modules.brands.infrastructure.tables import BrandRecord
from tests.files import image, pdf
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_first_images import jobs_of
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import BRANDS, act, get
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator
from tests.integration.test_studio_files import attach


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    return await complete_brand(app, client, ana)


async def choose(
    client: httpx.AsyncClient, creator: dict[str, str], conversation: Any, file_id: object
) -> httpx.Response:
    url = f"{BRANDS}/{conversation['brand']['id']}/logo"
    return await client.post(url, headers=creator, json={"file_id": str(file_id)})


async def upload(
    client: httpx.AsyncClient,
    creator: dict[str, str],
    conversation: Any,
    content: bytes | None = None,
) -> str:
    url = f"{CONVERSATIONS}/{conversation['id']}"
    attached = await attach(client, creator, url, content or image(), "logo.png")
    file_id: str = attached.json()["id"]
    return file_id


async def with_images(
    app: FastAPI, client: httpx.AsyncClient, creator: dict[str, str], conversation: Any
) -> None:
    assert (await accept(client, creator, conversation["brand"]["id"])).status_code == 200
    await make(app)


async def made(database: Database, conversation: Any, kind: ImageKind) -> list[UUID | None]:
    jobs = await jobs_of(database, conversation["brand"]["id"])
    return [job.file_id for job in jobs if job.kind is kind]


async def by_agent(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str], conversation: Any, **given: Any
) -> Any:
    """What the agent is told after trying it in a real turn."""
    await act(app, client, ana, conversation, ("save_brand_draft", given))
    llm: FakeLlmProvider = app.state.llm
    results = llm.requests[-1].history[-1]
    assert isinstance(results, ActionResults)
    return json.loads(results.results[-1].content)


async def test_the_creator_chooses_a_logo_and_changes_it(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    await with_images(app, client, ana, conversation)
    before = await get(client, ana, brand_id)
    assert before["logo_file_id"] is None
    assert "logo" in [item["code"] for item in before["missing"]["to_confirm"]]

    second = (await made(database, conversation, ImageKind.LOGO))[1]
    response = await choose(client, ana, conversation, second)
    assert response.status_code == 200
    chosen = response.json()
    assert (chosen["logo_file_id"], chosen["version"]) == (str(second), before["version"] + 1)
    assert "logo" not in [item["code"] for item in chosen["missing"]["to_confirm"]]
    assert await get(client, ana, brand_id) == chosen

    own = await upload(client, ana, conversation)
    assert (await choose(client, ana, conversation, own)).json()["logo_file_id"] == own
    again = (await choose(client, ana, conversation, own)).json()
    assert again["version"] == before["version"] + 2  # nothing changed the last time
    versions = (await get(client, ana, f"{brand_id}/versions"))["items"]
    assert [(v["brand"]["logo_file_id"], v["changed_by"]) for v in versions[:3]] == [
        (own, "creator"), (str(second), "creator"), (None, "agent"),
    ]  # fmt: skip


async def test_with_their_own_logo_none_are_made(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    own = await upload(client, ana, conversation)
    assert (await choose(client, ana, conversation, own)).status_code == 200
    await with_images(app, client, ana, conversation)
    assert await made(database, conversation, ImageKind.LOGO) == []
    assert (await get(client, ana, conversation["brand"]["id"]))["logo_file_id"] == own


async def test_what_cannot_be_the_logo(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    await with_images(app, client, ana, conversation)
    other = await complete_brand(app, client, ana)  # another brand of the same creator
    await with_images(app, client, ana, other)
    eve = await new_creator(client, "eve")
    hers = await complete_brand(app, client, eve)
    await with_images(app, client, eve, hers)

    not_its_logo = (409, "not_a_logo_of_this_brand")
    for file_id, expected in (
        ((await made(database, other, ImageKind.LOGO))[0], not_its_logo),
        ((await made(database, conversation, ImageKind.MAIN))[0], not_its_logo),
        (await upload(client, ana, conversation, pdf("Menu")), (409, "logo_not_an_image")),
        (await upload(client, ana, conversation, image()[:60]), (409, "logo_not_an_image")),
        ((await made(database, hers, ImageKind.LOGO))[0], (404, "file_not_found")),
        (await upload(client, eve, hers), (404, "file_not_found")),
        (uuid7(), (404, "file_not_found")),
    ):  # fmt: skip
        response = await choose(client, ana, conversation, file_id)
        assert (response.status_code, response.json()["code"]) == expected
    mine = (await made(database, conversation, ImageKind.LOGO))[0]
    assert (await choose(client, eve, conversation, mine)).json()["code"] == "brand_not_found"
    assert (await get(client, ana, conversation["brand"]["id"]))["logo_file_id"] is None


async def test_the_agent_saves_the_creators_choice(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    images: FakeImageGenerator = app.state.images
    images.prepare(ImageError("Try again later"))
    await with_images(app, client, ana, conversation)
    brand_id = conversation["brand"]["id"]
    logos = await made(database, conversation, ImageKind.LOGO)

    # The first one failed, and the others keep their numbers.
    for number in (1, 4, 0, -1):
        told = await by_agent(
            app, client, ana, conversation, logo={"source": "generated", "number": number}
        )
        assert (told["code"], told["details"]) == ("logo_not_found", {"finished_logos": [2, 3]})
    told = await by_agent(app, client, ana, conversation, logo={"source": "generated", "number": 2})
    assert "logo" not in told["still_missing"]["confirmation"]
    assert (await get(client, ana, brand_id))["logo_file_id"] == str(logos[1])

    await upload(client, ana, conversation, pdf("Menu"))
    own = await upload(client, ana, conversation)
    told = await by_agent(app, client, ana, conversation, logo={"source": "file", "number": 3})
    assert (told["code"], told["details"]) == ("file_not_found", {"files": 2})
    # If something is wrong, nothing is saved, not even the rest.
    told = await by_agent(
        app, client, ana, conversation, logo={"source": "file", "number": 1}, tone_of_voice="Dry"
    )
    assert told["code"] == "logo_not_an_image"
    brand = await get(client, ana, brand_id)
    assert (brand["logo_file_id"], brand["identity"]["tone_of_voice"]) == (str(logos[1]), "Fun")

    await by_agent(app, client, ana, conversation, logo={"source": "file", "number": 2})
    assert (await get(client, ana, brand_id))["logo_file_id"] == own
    [newest, *_] = (await get(client, ana, f"{brand_id}/versions"))["items"]
    assert (newest["changed_by"], newest["brand"]["logo_file_id"]) == ("agent", own)


async def test_a_confirmed_brand_keeps_its_logo(
    client: httpx.AsyncClient, database: Database, ana: dict[str, str], conversation: Any
) -> None:
    own = await upload(client, ana, conversation)
    async with database.transaction() as session:  # confirming comes in 6.1
        record = await session.get(BrandRecord, UUID(conversation["brand"]["id"]))
        assert record is not None
        record.status = "confirmed"
    response = await choose(client, ana, conversation, own)
    assert (response.status_code, response.json()["code"]) == (409, "brand_confirmed")
