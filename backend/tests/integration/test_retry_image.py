"""The creator retries a failed image (task 5.10, FR-26)."""

from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.modules.ai import ImageError
from melio.modules.ai.domain import images as rules
from melio.modules.ai.domain.images import ImageStatus
from melio.modules.brands.infrastructure.tables import BrandRecord
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_first_images import jobs_of
from tests.integration.test_make_images import USED, cost, make, paid
from tests.integration.test_studio_brands import BRANDS
from tests.integration.test_studio_conversations import new_creator
from tests.integration.test_studio_files import FILES

__all__ = ["paid"]  # a fixture


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def conversation(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    """Its first logo has failed, and the other images are ready."""
    images: FakeImageGenerator = app.state.images
    images.prepare(ImageError("Try again later", usage=USED))
    conversation = await complete_brand(app, client, ana)
    assert (await accept(client, ana, conversation["brand"]["id"])).status_code == 200
    await make(app)
    return conversation


async def retry(
    client: httpx.AsyncClient, creator: dict[str, str], brand_id: str, image_id: UUID
) -> httpx.Response:
    return await client.post(f"{BRANDS}/{brand_id}/images/{image_id}/retry", headers=creator)


async def test_a_failed_image_succeeds_on_retry(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    paid: None,
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    before = await cost(client, conversation)
    failed, *others = await jobs_of(database, brand_id)
    assert (failed.status, failed.attempts) == (ImageStatus.FAILED, 1)
    assert failed.cost_micro_usd > 0

    response = await retry(client, ana, brand_id, failed.id)
    assert response.status_code == 202
    assert response.json() == {
        "id": str(failed.id), "kind": "logo", "logo_number": 1, "dish_id": None,
        "status": "pending", "file_id": None, "download_link": None, "error": None,
    }  # fmt: skip
    assert (await retry(client, ana, brand_id, failed.id)).status_code == 409  # already waiting

    await make(app)
    done, *same = await jobs_of(database, brand_id)
    assert (done.status, done.attempts, done.error) == (ImageStatus.SUCCEEDED, 2, None)
    assert same == others
    assert (await client.get(f"{FILES}/{done.file_id}", headers=ana)).status_code == 200
    # Both attempts count.
    assert done.cost_micro_usd > failed.cost_micro_usd
    assert await cost(client, conversation) == before + done.cost_micro_usd - failed.cost_micro_usd
    # The retry asks for the same option as before, and not for a copy of another logo.
    requests = app.state.images.requests
    assert requests[-1] == requests[0]


async def test_an_image_that_did_not_fail_cannot_be_retried(
    client: httpx.AsyncClient, database: Database, ana: dict[str, str], conversation: Any
) -> None:
    brand_id = conversation["brand"]["id"]
    ready = (await jobs_of(database, brand_id))[1]
    response = await retry(client, ana, brand_id, ready.id)
    assert (response.status_code, response.json()["code"]) == (409, "image_status_conflict")
    assert (await jobs_of(database, brand_id))[1] == ready


async def test_only_my_own_images(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
) -> None:
    brand_id = conversation["brand"]["id"]
    failed = (await jobs_of(database, brand_id))[0]
    eve = await new_creator(client, "eve")
    other = (await complete_brand(app, client, eve))["brand"]["id"]
    for creator, brand, image_id in (
        (eve, brand_id, failed.id),
        (eve, other, failed.id),
        (ana, brand_id, uuid7()),
    ):
        assert (await retry(client, creator, brand, image_id)).status_code == 404
    assert (await jobs_of(database, brand_id))[0] == failed


async def test_a_retry_respects_the_limit(
    client: httpx.AsyncClient,
    database: Database,
    ana: dict[str, str],
    conversation: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brand_id = conversation["brand"]["id"]
    failed, *ready = await jobs_of(database, brand_id)
    monkeypatch.setattr(rules, "MAX_IMAGES", len(ready))
    response = await retry(client, ana, brand_id, failed.id)
    assert (response.status_code, response.json()["code"]) == (409, "too_many_images")
    assert (await jobs_of(database, brand_id))[0] == failed
    monkeypatch.setattr(rules, "MAX_IMAGES", len(ready) + 1)
    assert (await retry(client, ana, brand_id, failed.id)).status_code == 202


async def test_a_confirmed_brand_keeps_its_images(
    client: httpx.AsyncClient, database: Database, ana: dict[str, str], conversation: Any
) -> None:
    brand_id = conversation["brand"]["id"]
    failed = (await jobs_of(database, brand_id))[0]
    async with database.transaction() as session:  # confirming comes in 6.1
        record = await session.get(BrandRecord, UUID(brand_id))
        assert record is not None
        record.status = "confirmed"
    response = await retry(client, ana, brand_id, failed.id)
    assert (response.status_code, response.json()["code"]) == (409, "brand_confirmed")
