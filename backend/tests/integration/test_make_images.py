"""Making the images of a brand, from the request to the stored file (task 5.8)."""

import asyncio
import io
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melio import main
from melio.infra.context import context_opener
from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.events import ActorType
from melio.modules import ai
from melio.modules.ai import ImageError, ImageShape, ImageUsage
from melio.modules.ai.domain import pricing
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus
from melio.modules.files.infrastructure.repository import FileRepository
from tests.files import image
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_first_images import jobs_of
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import FILES, attach
from tests.integration.test_worker import running, until

IDEAS = {
    "logo_idea": "A taco with a Greek column",
    "packaging_idea": "A kraft box with a sticker",
    "tone_of_voice": "Cheeky",
    "story": "Call Ana on 600 123 456",
    "add_dishes": [
        {
            "name": "Taco\nd'Atenes",
            "description": "A pork gyros taco",
            "main_ingredients": ["pork", "tzatziki"],
            "price": 9,
        }
    ],
}
USED = ImageUsage(input_tokens=100, image_output_tokens=1_000)


@pytest.fixture
def images(app: FastAPI) -> FakeImageGenerator:
    images: FakeImageGenerator = app.state.images
    return images


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    """Its concept is accepted, so its images are waiting."""
    conversation = await complete_brand(app, client, ana)
    await act(app, client, ana, conversation, ("save_brand_draft", IDEAS))
    assert (await accept(client, ana, conversation["brand"]["id"])).status_code == 200
    return conversation


@pytest.fixture
def paid(monkeypatch: pytest.MonkeyPatch) -> None:
    """Half a dollar per million tokens of any kind."""
    price = pricing.ImagePrice(input=500_000, text_output=500_000, image_output=500_000)
    monkeypatch.setitem(pricing.IMAGE_PRICES, "fake", price)


async def make(app: FastAPI, limit: int = 100) -> None:
    open_context = context_opener(app.state)
    async with open_context() as ctx:
        jobs = await ai.take_pending_images(ctx, limit=limit)
    for job in jobs:
        await main.make_image(open_context, app.state.images, app.state.storage, job)


async def events(database: Database, *types: str) -> list[EventRecord]:
    async with database.transaction() as session:
        query = select(EventRecord).where(EventRecord.type.in_(types)).order_by(EventRecord.id)
        return list(await session.scalars(query))


async def cost(client: httpx.AsyncClient, conversation: Any) -> int:
    url = f"{HQ_BRANDS}/{conversation['brand']['id']}"
    opened = (await client.get(url, headers=HQ)).json()
    found: int = opened["conversation"]["ai_cost_micro_usd"]
    return found


async def first_job(database: Database, conversation: Any) -> ImageJob:
    return (await jobs_of(database, conversation["brand"]["id"]))[0]


async def test_images_are_stored_and_belong_to_the_creator(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
    paid: None,
) -> None:
    before = await cost(client, conversation)
    await make(app)
    jobs = await jobs_of(database, conversation["brand"]["id"])
    assert {job.status for job in jobs} == {ImageStatus.SUCCEEDED}
    assert len({job.file_id for job in jobs}) == len(jobs) == 10

    logo, dish = jobs[0], jobs[-1]
    downloaded = await client.get(f"{FILES}/{logo.file_id}", headers=ana)
    assert downloaded.headers["content-type"] == "image/png"
    assert "Opa%20G%C3%BCey%20-%20logo.png" in downloaded.headers["content-disposition"]
    assert Image.open(io.BytesIO(downloaded.content)).mode == "RGBA"
    downloaded = await client.get(f"{FILES}/{dish.file_id}", headers=ana)
    assert downloaded.headers["content-type"] == "image/jpeg"
    assert "Taco%20d%27Atenes%20-%20dish.jpg" in downloaded.headers["content-disposition"]
    eve = await new_creator(client, "eve")
    assert (await client.get(f"{FILES}/{logo.file_id}", headers=eve)).status_code == 404

    recorded = await events(database, "ImageGenerated", "ImageFailed")
    assert {event.type for event in recorded} == {"ImageGenerated"}
    assert [event.record_id for event in recorded] == [job.id for job in jobs]
    assert recorded[0].actor_type == ActorType.SYSTEM
    assert str(recorded[0].creator_id) == ana["X-Dev-Creator-Id"]
    assert recorded[0].details == {
        "brand_id": conversation["brand"]["id"],
        "kind": "logo",
        "file_id": str(logo.file_id),
    }

    assert [job.cost_micro_usd for job in jobs] == [8] * 10  # 7.5, rounded up
    assert await cost(client, conversation) == before + 80


async def test_what_is_asked_for(
    app: FastAPI, images: FakeImageGenerator, database: Database, conversation: Any
) -> None:
    await make(app)
    jobs = await jobs_of(database, conversation["brand"]["id"])
    asked = dict(zip([job.id for job in jobs], images.requests, strict=True))
    logos = [asked[job.id] for job in jobs if job.kind is ImageKind.LOGO]
    assert len({logo.prompt for logo in logos}) == 3  # three different options
    for logo in logos:
        assert (logo.shape, logo.transparent_background) == (ImageShape.SQUARE, True)
        for expected in (
            'The only text is "Opa Güey"', "- Colors: Orange #FF6600", "- Typography: Round",
            "- Logo idea: A taco with a Greek column", "- Personality: Cheeky",
        ):  # fmt: skip
            assert expected in logo.prompt

    [main_image] = [asked[job.id] for job in jobs if job.kind is ImageKind.MAIN]
    assert "- Dishes: Dish 0; Dish 1; Dish 2; Dish 3; Taco d'Atenes" in main_image.prompt
    [packaging] = [asked[job.id] for job in jobs if job.kind is ImageKind.PACKAGING]
    assert "- Packaging: A kraft box with a sticker" in packaging.prompt
    dish = asked[jobs[-1].id]
    assert "- Dish: Taco d'Atenes" in dish.prompt  # in one line
    assert "- Description: A pork gyros taco" in dish.prompt
    assert "- Ingredients: pork, tzatziki" in dish.prompt
    for photo in (main_image, packaging, dish):
        assert (photo.shape, photo.transparent_background) == (ImageShape.LANDSCAPE, False)
        assert "No text" in photo.prompt
        assert "Opa Güey" not in photo.prompt  # or the model would write it


async def test_contact_details_never_reach_the_image_provider(
    app: FastAPI, images: FakeImageGenerator, ana: dict[str, str], conversation: Any
) -> None:
    await make(app)
    everything = "\n".join(request.prompt for request in images.requests).casefold()
    assert "taco" in everything
    # The email, the account, the ID, and what the creator wrote in the story.
    for private in ("@", "example.com", "tiktok", ana["X-Dev-Creator-Id"], "600 123", "call ana"):
        assert private not in everything


async def test_a_failed_image_only_affects_itself(
    app: FastAPI,
    client: httpx.AsyncClient,
    images: FakeImageGenerator,
    database: Database,
    conversation: Any,
    paid: None,
) -> None:
    before = await cost(client, conversation)
    images.prepare(
        ImageError("No", code="image_refused", usage=USED), ImageError("Try again later"), None
    )
    await make(app, limit=3)
    jobs = (await jobs_of(database, conversation["brand"]["id"]))[:3]
    assert [(job.error, job.cost_micro_usd) for job in jobs] == [
        ("image_refused", 550), ("image_unavailable", 0), (None, 8),
    ]  # fmt: skip
    assert [job.file_id is None for job in jobs] == [True, True, False]
    assert await cost(client, conversation) == before + 558  # a failed one can cost something
    failed = await events(database, "ImageFailed")
    assert [event.details["error"] for event in failed] == ["image_refused", "image_unavailable"]


async def test_an_image_that_is_no_longer_needed_costs_nothing(
    app: FastAPI,
    client: httpx.AsyncClient,
    images: FakeImageGenerator,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    await act(
        app, client, ana, conversation,
        ("save_brand_draft", {"remove_dishes": ["Dish 0"]}),
    )  # fmt: skip
    await make(app)
    jobs = await jobs_of(database, conversation["brand"]["id"])
    [failed] = [job for job in jobs if job.status is ImageStatus.FAILED]
    assert (failed.kind, failed.error) == (ImageKind.DISH, "image_not_needed")
    assert len(images.requests) == len(jobs) - 1


async def test_an_image_that_cannot_be_recorded(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    storage: LocalFileStorage,
    conversation: Any,
    paid: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It is already paid for, so its cost counts, and it leaves no file behind."""
    before = await cost(client, conversation)
    saved: list[str] = []
    save = LocalFileStorage.save

    async def remember(self: LocalFileStorage, content: bytes) -> str:
        saved.append(await save(self, content))
        return saved[-1]

    async def fails(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(LocalFileStorage, "save", remember)
    monkeypatch.setattr(FileRepository, "add", fails)
    await make(app, limit=1)
    job = await first_job(database, conversation)
    assert (job.status, job.error, job.cost_micro_usd) == (ImageStatus.FAILED, "internal_error", 8)
    assert await cost(client, conversation) == before + 8
    [location] = saved
    with pytest.raises(FileNotFoundError):
        await storage.read(location)


async def test_the_worker_stops_while_an_image_is_recorded(
    app: FastAPI,
    images: FakeImageGenerator,
    database: Database,
    storage: LocalFileStorage,
    ana: dict[str, str],
    conversation: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An image that is ready always has its file."""
    saved_already = asyncio.Event()
    close = AsyncSession.close

    async def slow(self: AsyncSession) -> None:
        await close(self)  # after the commit
        if images.requests:
            saved_already.set()
            await asyncio.sleep(0.05)

    with monkeypatch.context() as patched:
        patched.setattr(AsyncSession, "close", slow)
        making = asyncio.create_task(make(app, limit=1))
        async with asyncio.timeout(5):
            await saved_already.wait()
        making.cancel()
        with pytest.raises(asyncio.CancelledError):
            await making

    job = await first_job(database, conversation)
    assert (job.status, job.attempts) == (ImageStatus.SUCCEEDED, 1)
    assert job.file_id is not None
    async with database.transaction() as session:
        creator_id = UUID(ana["X-Dev-Creator-Id"])
        file = await FileRepository(session).get(job.file_id, creator_id=creator_id)
    assert len(await storage.read(file.location)) == file.size


async def test_generated_images_are_not_attached_files(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    """They do not use up the creator's 10 files, and the agent does not get them."""
    await make(app)
    url = f"{CONVERSATIONS}/{conversation['id']}"
    for _ in range(10):
        assert (await attach(client, ana, url, image(), "photo.png")).status_code == 201
    assert (await attach(client, ana, url, image(), "photo.png")).status_code == 409
    job = await first_job(database, conversation)
    async with database.transaction() as session:
        repository = FileRepository(session)
        creator_id = UUID(ana["X-Dev-Creator-Id"])
        attached = await repository.attached_to(UUID(conversation["id"]), creator_id=creator_id)
        assert {file.name for file in attached} == {"photo.png"}
        assert job.file_id is not None
        generated = await repository.get(job.file_id, creator_id=creator_id)
    assert (generated.is_generated, generated.rights_confirmed_at) == (True, None)


async def test_the_worker_makes_them(app: FastAPI, database: Database, conversation: Any) -> None:
    jobs = await jobs_of(database, conversation["brand"]["id"])
    async with running(app.state.settings):
        await until(database, jobs, *[ImageStatus.SUCCEEDED] * len(jobs))
