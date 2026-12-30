"""Everything about a creator is deleted, or nothing is (task 7.1, FR-33)."""

import asyncio
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import context_opener
from melio.infra.database import Base, Database
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import PreparedReply
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.clock import FixedClock
from melio.kernel.errors import NotFoundError
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.ai import GeneratedImage, ImageRequest, take_pending_images
from melio.modules.ai.application.images import make_image
from melio.modules.partners.application.deletion import Deletion, delete_creator
from tests.files import pdf
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import attach
from tests.integration.test_turns import leave_after_the_first_piece

type Tables = dict[str, list[dict[str, Any]]]


async def everything(database: Database) -> Tables:
    """Every row of every table."""
    async with database.transaction() as session:
        return {
            table.name: [dict(row) for row in (await session.execute(select(table))).mappings()]
            for table in Base.metadata.sorted_tables
        }


async def with_data_everywhere(app: FastAPI, client: httpx.AsyncClient, name: str) -> Any:
    """A creator with rows in every table. HQ has opened their brand too."""
    creator = await new_creator(client, name)
    conversation = await complete_brand(app, client, creator)
    url = f"{CONVERSATIONS}/{conversation['id']}"
    assert (await attach(client, creator, url, pdf("Tacos"), "recipe.pdf")).status_code == 201
    recipe = {"name": "Tacos", "source": "file", "file_number": 1}
    await act(app, client, creator, conversation, ("save_recipe", recipe))
    brand_id = conversation["brand"]["id"]
    assert (await accept(client, creator, brand_id)).status_code == 200
    await make(app)
    assert (await client.get(f"{HQ_BRANDS}/{brand_id}", headers=HQ)).status_code == 200
    return creator, conversation


async def delete(app: FastAPI, creator: dict[str, str]) -> Deletion:
    async with context_opener(app.state)() as ctx:
        return await delete_creator(
            ctx, UUID(creator["X-Dev-Creator-Id"]), actor=ActorType.HQ, actor_id="marta"
        )


async def test_every_table_is_empty_afterwards(
    app: FastAPI, client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    ana, conversation = await with_data_everywhere(app, client, "ana")
    before = await everything(database)
    assert before.pop("files_pending_removals") == []
    # If this fails, there is a new table: give it data above and make sure that it is deleted.
    assert [name for name, rows in before.items() if not rows] == []

    deletion = await delete(app, ana)
    after = await everything(database)
    [proof] = after.pop("events")
    # The files themselves are still to be removed, and nothing says whose they were.
    kept = {f[column] for f in before["files_files"] for column in ("location", "copy_location")}
    removals = after.pop("files_pending_removals")
    assert {removal["location"] for removal in removals} == kept - {None}
    assert set(removals[0]) == {"id", "location", "next_try_at", "created_at", "updated_at"}
    assert [name for name, rows in after.items() if rows] == []

    # Only a new ID, the date and who did it.
    assert deletion == Deletion(id=proof["record_id"], deleted_at=clock.now())
    assert (proof["type"], proof["record_type"]) == ("CreatorDeleted", "deletion")
    assert (proof["occurred_at"], proof["actor_type"]) == (clock.now(), ActorType.HQ)
    assert (proof["actor_id"], proof["creator_id"], proof["details"]) == ("marta", None, {})
    known = {ana["X-Dev-Creator-Id"], conversation["id"], conversation["brand"]["id"]}
    assert not known & {str(value) for value in proof.values()}


async def test_other_creators_keep_everything(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    await with_data_everywhere(app, client, "eva")
    before = await everything(database)
    ana, _ = await with_data_everywhere(app, client, "ana")
    await delete(app, ana)
    after = await everything(database)
    after["events"] = [e for e in after["events"] if e["type"] != "CreatorDeleted"]
    after["files_pending_removals"] = []
    assert after == before


@pytest.mark.parametrize("moment", ["CreatorDeletionRequested", "CreatorDeleted"])
async def test_a_failure_halfway_leaves_everything(
    app: FastAPI, client: httpx.AsyncClient, database: Database, moment: str
) -> None:
    """After the other modules have deleted their part, and at the very end."""
    ana, _ = await with_data_everywhere(app, client, "ana")
    before = await everything(database)

    async def fail(_: AsyncSession, __: DomainEvent) -> None:
        raise RuntimeError("Something broke")

    app.state.events.subscribe(moment, fail)
    with pytest.raises(RuntimeError):
        await delete(app, ana)
    assert await everything(database) == before


async def test_somebody_who_does_not_exist(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    await delete(app, ana)
    before = await everything(database)
    with pytest.raises(NotFoundError):
        await delete(app, ana)  # a second time
    assert await everything(database) == before


async def test_an_image_that_was_being_made_leaves_nothing(
    app: FastAPI, client: httpx.AsyncClient, database: Database, storage: LocalFileStorage
) -> None:
    ana = await new_creator(client)
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]
    assert (await accept(client, ana, brand_id)).status_code == 200
    open_context = context_opener(app.state)
    async with open_context() as ctx:
        during, later = await take_pending_images(ctx, limit=2)

    class Slow(FakeImageGenerator):
        async def generate(self, request: ImageRequest) -> GeneratedImage:
            await delete(app, ana)
            return await super().generate(request)

    await make_image(open_context, Slow(), storage, during)
    # Taken before the deletion, but not started: nothing is spent on it.
    unused = FakeImageGenerator()
    await make_image(open_context, unused, storage, later)
    assert unused.requests == []

    after = await everything(database)
    assert [event["type"] for event in after.pop("events")] == ["CreatorDeleted"]
    assert [name for name, rows in after.items() if rows] == []
    folder = app.state.settings.data_dir / "files"
    assert not folder.exists() or list(folder.iterdir()) == []


async def test_a_reply_that_was_being_written_leaves_nothing(
    app: FastAPI, live: httpx.AsyncClient, database: Database, gate: asyncio.Event
) -> None:
    ana = await new_creator(live)
    conversation = (await live.post(CONVERSATIONS, headers=ana)).json()
    concept = {"language": "ca", "main_cuisine": "Greek"}
    app.state.llm.prepare(
        PreparedReply(text="Un moment.", actions=(("save_restaurant_concept", concept),))
    )
    await leave_after_the_first_piece(live, f"{CONVERSATIONS}/{conversation['id']}", ana, "Hola")
    await delete(app, ana)
    gate.set()
    async with asyncio.timeout(5):
        while app.state.turns.is_replying(UUID(conversation["id"])):  # noqa: ASYNC110
            await asyncio.sleep(0.02)

    after = await everything(database)
    assert [event["type"] for event in after.pop("events")] == ["CreatorDeleted"]
    assert [name for name, rows in after.items() if rows] == []
