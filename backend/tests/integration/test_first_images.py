"""Accepting the concept asks for the first images (task 5.7, FR-23 and FR-24)."""

from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.kernel.ids import Uuid7IdGenerator
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.brands.infrastructure.tables import BrandRecord
from tests.integration.test_accept_concept import accept, acceptances, complete_brand
from tests.integration.test_studio_brands import act, get
from tests.integration.test_studio_conversations import new_creator

PACKAGING = ("save_brand_draft", {"packaging_idea": "A kraft box with a sticker"})
DISHES = [ImageKind.DISH] * 4


async def jobs_of(database: Database, brand_id: str) -> list[ImageJob]:
    async with database.transaction() as session:
        return await ImageJobRepository(session).of_brand(UUID(brand_id))


@pytest.mark.parametrize(
    ("has_logo", "has_packaging", "expected"),
    [
        (False, True, [*[ImageKind.LOGO] * 3, ImageKind.MAIN, ImageKind.PACKAGING, *DISHES]),
        (False, False, [*[ImageKind.LOGO] * 3, ImageKind.MAIN, *DISHES]),
        (True, True, [ImageKind.MAIN, ImageKind.PACKAGING, *DISHES]),
        (True, False, [ImageKind.MAIN, *DISHES]),
    ],
)
async def test_the_first_images(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    has_logo: bool,
    has_packaging: bool,
    expected: list[ImageKind],
) -> None:
    ana = await new_creator(client)
    conversation = await complete_brand(app, client, ana)
    brand_id = conversation["brand"]["id"]
    if has_packaging:
        await act(app, client, ana, conversation, PACKAGING)
    if has_logo:
        async with database.transaction() as session:  # choosing one comes in 5.12
            record = await session.get(BrandRecord, UUID(brand_id))
            assert record is not None
            record.logo_file_id = uuid7()
    assert await jobs_of(database, brand_id) == []

    assert (await accept(client, ana, brand_id)).status_code == 200
    jobs = await jobs_of(database, brand_id)
    assert [job.kind for job in jobs] == expected
    dishes = (await get(client, ana, brand_id))["dishes"]
    made = [str(job.dish_id) for job in jobs if job.kind is ImageKind.DISH]
    assert made == [dish["id"] for dish in dishes]  # one each, in the order of the menu
    assert {job.status for job in jobs} == {ImageStatus.PENDING}
    assert {str(job.conversation_id) for job in jobs} == {conversation["id"]}
    assert app.state.images.requests == []  # the request does not wait for them

    await accept(client, ana, brand_id)
    assert len(await jobs_of(database, brand_id)) == len(expected)  # asked for only once


async def test_a_refused_concept_has_no_images(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    conversation = await complete_brand(app, client, ana)
    brand_id = conversation["brand"]["id"]
    await act(app, client, ana, conversation, ("save_brand_draft", {"remove_dishes": ["Dish 0"]}))
    assert (await accept(client, ana, brand_id)).status_code == 409
    assert await jobs_of(database, brand_id) == []


async def test_without_its_images_the_concept_is_not_accepted(
    app: FastAPI, client: httpx.AsyncClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await new_creator(client)
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]

    def fails(_: Uuid7IdGenerator) -> UUID:
        raise RuntimeError("Unexpected")

    with monkeypatch.context() as broken:
        broken.setattr(Uuid7IdGenerator, "new_id", fails)
        assert (await accept(client, ana, brand_id)).status_code == 500
    assert (await get(client, ana, brand_id))["concept_accepted_at"] is None
    assert await acceptances(database) == []

    assert (await accept(client, ana, brand_id)).status_code == 200  # and it can be repeated
    assert len(await jobs_of(database, brand_id)) == 8
