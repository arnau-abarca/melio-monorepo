"""HQ opens a brand with its files, images and history, and downloads them (task 6.9, FR-32)."""

from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.modules.ai import ImageError
from tests.files import image, pdf
from tests.integration.test_accept_concept import COMPLETE, accept
from tests.integration.test_hq_access import PAU, recorded
from tests.integration.test_hq_brands import BRANDS, start
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import CONCEPT, act, get
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import attach

FILES = "/v1/hq/files"


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


async def opened(client: httpx.AsyncClient, brand_id: str) -> Any:
    response = await client.get(f"{BRANDS}/{brand_id}", headers=HQ)
    assert response.status_code == 200
    return response.json()


async def test_a_full_brand_and_the_download_of_its_files(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    conversation = await start(client, ana)
    brand_id = conversation["brand"]["id"]
    url = f"{CONVERSATIONS}/{conversation['id']}"
    recipe = (await attach(client, ana, url, pdf("Tacos"), "La recepta.pdf")).json()
    logo = (await attach(client, ana, url, image(), "logo.png")).json()
    other = await start(client, ana)  # nothing of this one can appear in the first
    await attach(client, ana, f"{CONVERSATIONS}/{other['id']}", image(), "other.png")
    await act(
        app, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT),
        ("save_brand_draft", COMPLETE | {"logo": {"source": "file", "number": 2}}),
    )  # fmt: skip
    assert (await accept(client, ana, brand_id)).status_code == 200
    generator: FakeImageGenerator = app.state.images
    generator.prepare(ImageError("The image service is not available"))
    await make(app)

    brand = await opened(client, brand_id)
    links = {file["id"]: f"{FILES}/{file['id']}" for file in (recipe, logo)}
    assert brand["files"] == [
        file | {"download_link": links[file["id"]]} for file in (recipe, logo)
    ]
    assert brand["logo_file_id"] == logo["id"]
    assert brand["versions"]
    assert brand["conversation"]["messages"]

    # The same images as the creator sees, with HQ's own links, and more about each one.
    mine = (await get(client, ana, brand_id))["images"]
    assert len(brand["images"]) == len(mine) == 5
    for seen, one in zip(brand["images"], mine, strict=True):
        link = f"{FILES}/{one['file_id']}" if one["file_id"] else None
        assert seen | one | {"download_link": link} == seen
        assert (seen["attempts"], seen["cost_micro_usd"]) == (1, 0)
        assert seen["created_at"]
    failed, *ready = brand["images"]
    assert (failed["status"], failed["error"]) == ("failed", "image_unavailable")

    # What has happened, from the first message.
    assert [event["type"] for event in brand["events"]] == [
        "ConversationStarted",
        "BrandVersionCreated",
        "ConceptIdentified",
        "BrandVersionCreated",
        "ConceptAccepted",
        "ImageFailed",
        *["ImageGenerated"] * 4,
    ]
    accepted = brand["events"][4]
    assert (accepted["actor"], accepted["hq_user"]) == ("creator", None)
    assert (accepted["record_type"], accepted["record_id"]) == ("brand", brand_id)
    assert accepted["occurred_at"]
    assert accepted["details"]["version"] == 2

    downloaded = await client.get(links[recipe["id"]], headers=PAU)
    assert (downloaded.status_code, downloaded.content) == (200, pdf("Tacos"))
    assert downloaded.headers["content-type"] == "application/pdf"
    assert "La%20recepta.pdf" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    photo = await client.get(ready[0]["download_link"], headers=PAU)
    assert photo.headers["content-type"] == "image/jpeg"

    first, second = await recorded(database, "FileDownloaded")
    assert (first.actor_id, first.record_type) == ("pau", "file")
    assert first.record_id == UUID(recipe["id"])
    assert first.creator_id == UUID(ana["X-Dev-Creator-Id"])
    assert first.details == {"conversation_id": conversation["id"], "file_type": "pdf"}
    assert second.record_id == UUID(ready[0]["file_id"])

    # And whoever opens the brand later sees them too.
    history = (await opened(client, brand_id))["events"]
    assert history[:-3] == brand["events"]
    assert [(event["type"], event["actor"], event["hq_user"]) for event in history[-3:]] == [
        ("BrandViewed", "hq", "marta"),
        ("FileDownloaded", "hq", "pau"),
        ("FileDownloaded", "hq", "pau"),
    ]


async def test_a_logo_attached_in_another_conversation(
    client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    other = f"{CONVERSATIONS}/{(await start(client, ana))['id']}"
    logo = (await attach(client, ana, other, image(), "logo.png")).json()
    await attach(client, ana, other, image(), "not the logo.png")
    conversation = await start(client, ana)
    brand_id = conversation["brand"]["id"]
    url = f"{CONVERSATIONS}/{conversation['id']}"
    recipe = (await attach(client, ana, url, pdf("Tacos"), "recipe.pdf")).json()
    chosen = await client.post(
        f"/v1/studio/brands/{brand_id}/logo", headers=ana, json={"file_id": logo["id"]}
    )
    assert chosen.status_code == 200

    found = (await opened(client, brand_id))["files"]
    assert [file["id"] for file in found] == [logo["id"], recipe["id"]]
    assert (await client.get(found[0]["download_link"], headers=PAU)).status_code == 200
    assert "FileDownloaded" in [e["type"] for e in (await opened(client, brand_id))["events"]]


async def test_an_empty_brand(client: httpx.AsyncClient, ana: dict[str, str]) -> None:
    brand = await opened(client, (await start(client, ana))["brand"]["id"])
    assert (brand["files"], brand["images"], brand["events"]) == ([], [], [])


async def test_only_hq_and_only_files_that_exist(
    client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    url = f"{CONVERSATIONS}/{(await start(client, ana))['id']}"
    file = (await attach(client, ana, url, image(), "logo.png")).json()
    unknown = await client.get(f"{FILES}/{uuid7()}", headers=HQ)
    assert (unknown.status_code, unknown.json()["code"]) == (404, "file_not_found")
    assert (await client.get(f"{FILES}/{file['id']}", headers=ana)).status_code == 401
    assert await recorded(database) == []


async def test_a_download_that_fails_is_not_recorded(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    url = f"{CONVERSATIONS}/{(await start(client, ana))['id']}"
    file = (await attach(client, ana, url, image(), "logo.png")).json()
    folder = app.state.settings.data_dir / "files"
    everything = [path for path in folder.rglob("*") if path.is_file()]
    [stored] = [path for path in everything if path.read_bytes() == image()]
    stored.unlink()
    assert (await client.get(f"{FILES}/{file['id']}", headers=HQ)).status_code == 500
    assert await recorded(database) == []
