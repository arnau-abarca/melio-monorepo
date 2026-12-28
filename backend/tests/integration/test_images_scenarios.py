"""Acceptance scenarios 4 and 9 of the spec: a creator's own logo and recipe, and an image that
fails (task 5.14). The background worker makes the images, as in the real application.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from melio import worker
from melio.integrations.images.fake import FakeImageGenerator
from melio.modules.ai import GeneratedImage, ImageError, ImageRequest
from tests.files import image, pdf
from tests.integration.test_accept_concept import COMPLETE, accept
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_brands import BRANDS, CONCEPT, act, get
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import FILES, attach

RECIPE = "Tacos de la yaya\n- 1 kg de cordero\n- Comino, sin pasarse!!"


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def working(app: FastAPI) -> AsyncIterator[FastAPI]:
    """The application with its worker."""
    await app.state.worker.start()
    yield app
    await app.state.worker.close()


async def until(
    app: FastAPI,
    client: httpx.AsyncClient,
    creator: dict[str, str],
    brand_id: str,
    ready: Callable[[list[str]], bool],
) -> Any:
    """Asks for the brand again and again, like the website, until its images are like this."""
    app.state.worker.wake()  # or it would take up to two seconds to notice
    async with asyncio.timeout(10):
        while True:
            brand = await get(client, creator, brand_id)
            if ready([one["status"] for one in brand["images"]]):
                return brand
            await asyncio.sleep(0.02)


def finished(statuses: list[str]) -> bool:
    return "pending" not in statuses


async def test_scenario_4_their_own_logo_and_a_pdf_recipe(
    working: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    """Both appear in the brand, and Melio makes no logos."""
    conversation = await start(client, ana)
    brand_id = conversation["brand"]["id"]
    url = f"{CONVERSATIONS}/{conversation['id']}"
    logo = (await attach(client, ana, url, image(), "logo.png")).json()
    recipe = (await attach(client, ana, url, pdf(RECIPE), "tacos.pdf")).json()

    # "This is my logo, and this is my grandmother's recipe."
    await act(
        working, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT),
        ("save_brand_draft", COMPLETE | {"logo": {"source": "file", "number": 1}}),
        ("save_recipe", {"name": "Tacos", "source": "file", "file_number": 2, "dish": "Dish 0"}),
    )  # fmt: skip
    assert (await accept(client, ana, brand_id)).status_code == 200
    brand = await until(working, client, ana, brand_id, finished)

    assert brand["logo_file_id"] == logo["id"]
    assert "logo" not in [item["code"] for item in brand["missing"]["to_confirm"]]
    downloaded = await client.get(f"{FILES}/{brand['logo_file_id']}", headers=ana)
    assert downloaded.content == image()  # exactly as they sent it
    [saved] = brand["recipes"]
    assert (saved["original_text"], saved["source_file_id"]) == (RECIPE, recipe["id"])
    assert saved["dish_id"] == brand["dishes"][0]["id"]

    assert [one["kind"] for one in brand["images"]] == ["main", *["dish"] * 4]
    assert {one["status"] for one in brand["images"]} == {"ready"}
    generator: FakeImageGenerator = working.state.images
    assert not [asked for asked in generator.requests if asked.transparent_background]

    # HQ sees the same logo and recipe.
    in_hq = (await client.get(f"{HQ_BRANDS}/{brand_id}", headers=HQ)).json()
    assert (in_hq["logo_file_id"], in_hq["recipes"]) == (logo["id"], [saved])


async def test_scenario_9_an_image_fails_and_the_creator_continues(
    working: FastAPI,
    client: httpx.AsyncClient,
    ana: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The chat goes on while the images are made, and the retry succeeds."""
    generator: FakeImageGenerator = working.state.images
    generator.prepare(ImageError("The image service is not available"))
    monkeypatch.setattr(worker, "AT_ONCE", 1)  # so that the first one is the one that fails
    others = asyncio.Event()
    generate = FakeImageGenerator.generate

    async def only_the_first(self: FakeImageGenerator, request: ImageRequest) -> GeneratedImage:
        is_first = not self.requests
        try:
            return await generate(self, request)
        finally:
            if not is_first:
                await others.wait()

    monkeypatch.setattr(FakeImageGenerator, "generate", only_the_first)
    conversation = await start(client, ana)
    brand_id = conversation["brand"]["id"]
    await act(
        working, client, ana, conversation,
        ("save_restaurant_concept", CONCEPT), ("save_brand_draft", COMPLETE),
    )  # fmt: skip
    assert (await accept(client, ana, brand_id)).status_code == 200
    brand = await until(working, client, ana, brand_id, lambda found: "failed" in found)
    failed, *rest = brand["images"]
    assert (failed["kind"], failed["error"]) == ("logo", "image_unavailable")
    assert {one["status"] for one in rest} == {"pending"}

    # One has failed and the rest are being made, and the creator changes the brand.
    await act(working, client, ana, conversation, ("save_brand_draft", {"tone_of_voice": "Dry"}))
    brand = await get(client, ana, brand_id)
    assert brand["identity"]["tone_of_voice"] == "Dry"
    assert {one["status"] for one in brand["images"][1:]} == {"pending"}

    others.set()
    brand = await until(working, client, ana, brand_id, finished)
    assert [one["status"] for one in brand["images"]] == ["failed", *["ready"] * 7]

    url = f"{BRANDS}/{brand_id}/images/{failed['id']}/retry"
    assert (await client.post(url, headers=ana)).status_code == 202
    brand = await until(working, client, ana, brand_id, finished)
    logo = brand["images"][0]
    assert (logo["id"], logo["status"], logo["error"]) == (failed["id"], "ready", None)
    assert (await client.get(logo["download_link"], headers=ana)).status_code == 200
    chosen = await client.post(
        f"{BRANDS}/{brand_id}/logo", headers=ana, json={"file_id": logo["file_id"]}
    )
    assert chosen.json()["logo_file_id"] == logo["file_id"]
