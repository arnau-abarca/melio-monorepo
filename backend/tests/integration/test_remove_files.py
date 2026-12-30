"""The files of a deleted creator are removed from the storage (task 7.2)."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import context_opener
from melio.infra.database import Database
from melio.infra.settings import Settings
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.clock import FixedClock
from melio.kernel.events import DomainEvent
from melio.modules.ai import take_pending_images
from melio.modules.ai.application.images import make_image
from melio.modules.files.application import deletion
from tests.files import image
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_delete_creator import delete, everything, with_data_everywhere
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator
from tests.integration.test_studio_files import attach
from tests.integration.test_worker import running


def in_storage(settings: Settings) -> set[str]:
    return {file.name for file in (settings.data_dir / "files").iterdir()}


async def with_files(app: FastAPI, client: httpx.AsyncClient, name: str) -> dict[str, str]:
    """A PDF, a photo with its smaller copy, and the images that Melio made."""
    creator, conversation = await with_data_everywhere(app, client, name)
    url = f"{CONVERSATIONS}/{conversation['id']}"
    photo = await attach(client, creator, url, image(), "photo.png")
    assert photo.status_code == 201
    headers: dict[str, str] = creator
    return headers


async def pending(database: Database) -> list[dict[str, Any]]:
    return (await everything(database))["files_pending_removals"]


async def until(done: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not done():  # noqa: ASYNC110 - the worker has no event for this
            await asyncio.sleep(0.02)


async def nothing_pending(database: Database) -> None:
    """A file goes a moment before its place in the list. If the application stops in between,
    the next start finishes it, so wait for this before stopping."""
    async with asyncio.timeout(5):
        while await pending(database):  # noqa: ASYNC110 - the worker has no event for this
            await asyncio.sleep(0.02)


async def test_the_worker_removes_them_and_only_them(
    app: FastAPI, client: httpx.AsyncClient, database: Database, settings: Settings
) -> None:
    await with_files(app, client, "eva")
    others = in_storage(settings)
    ana = await with_files(app, client, "ana")
    assert len(in_storage(settings)) == 2 * len(others)
    await delete(app, ana)

    async with running(settings):
        await until(lambda: in_storage(settings) == others)
        await nothing_pending(database)


async def test_a_deletion_that_is_undone_keeps_the_files(
    app: FastAPI, client: httpx.AsyncClient, database: Database, settings: Settings
) -> None:
    ana = await with_files(app, client, "ana")
    files = in_storage(settings)

    async def fail(_: AsyncSession, __: DomainEvent) -> None:
        raise RuntimeError("Something broke")

    app.state.events.subscribe("CreatorDeleted", fail)
    with pytest.raises(RuntimeError):
        await delete(app, ana)
    await deletion.remove_pending_files(context_opener(app.state), app.state.storage)
    assert await pending(database) == []
    assert in_storage(settings) == files


async def test_one_that_cannot_be_removed_is_tried_again_after_a_restart(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    settings: Settings,
    clock: FixedClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana = await with_files(app, client, "ana")
    stuck = sorted(in_storage(settings))[0]
    await delete(app, ana)
    tries = 0
    remove = LocalFileStorage.delete

    async def fails_for_one(self: LocalFileStorage, location: str) -> None:
        nonlocal tries
        if location == stuck:
            tries += 1
            raise PermissionError("In use")
        await remove(self, location)

    open_context = context_opener(app.state)
    with monkeypatch.context() as broken:
        broken.setattr(LocalFileStorage, "delete", fails_for_one)
        await deletion.remove_pending_files(open_context, app.state.storage)
        assert in_storage(settings) == {stuck}  # it does not hold up the others
        [left] = await pending(database)
        assert (left["location"], left["next_try_at"]) == (
            stuck,
            clock.now() + timedelta(minutes=1),
        )
        await deletion.remove_pending_files(open_context, app.state.storage)
        assert tries == 1  # not all the time

    # The clock of a new start is the real one, so the minute may not be over yet.
    async with database.transaction() as session:
        repository = deletion.FileRepository(session)
        await repository.postpone_removals([stuck], clock.now() - timedelta(days=365))
    async with running(settings):
        await nothing_pending(database)
    assert in_storage(settings) == set()


async def test_one_that_is_already_gone(
    app: FastAPI, client: httpx.AsyncClient, database: Database, settings: Settings
) -> None:
    """Such as when the application stopped just after removing it."""
    ana = await with_files(app, client, "ana")
    (settings.data_dir / "files" / sorted(in_storage(settings))[0]).unlink()
    await delete(app, ana)
    await deletion.remove_pending_files(context_opener(app.state), app.state.storage)
    assert (in_storage(settings), await pending(database)) == (set(), [])


async def test_a_busy_database_does_not_stop_the_worker(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana = await with_files(app, client, "ana")
    await delete(app, ana)
    remove, calls = deletion.remove_pending_files, 0

    async def fails_first(*args: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("database is locked")
        await remove(*args)

    monkeypatch.setattr(deletion, "remove_pending_files", fails_first)
    monkeypatch.setattr("melio.worker.PAUSE", 0.01)
    async with running(settings):
        await until(lambda: in_storage(settings) == set())


async def test_a_file_stored_during_the_deletion_is_tried_again_too(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An attached photo, with its smaller copy. It has no record, so only the list knows it."""
    ana = await new_creator(client)
    conversation = (await client.post(CONVERSATIONS, headers=ana)).json()
    delete_after_saving(app, ana, monkeypatch, files=2)
    with monkeypatch.context() as broken:
        broken.setattr(LocalFileStorage, "delete", in_use)
        url = f"{CONVERSATIONS}/{conversation['id']}"
        photo = await attach(client, ana, url, image(), "photo.png")
    assert photo.status_code == 404
    await the_list_has_them(app, database, settings, count=2)


async def test_an_image_stored_during_the_deletion_is_tried_again_too(
    app: FastAPI,
    client: httpx.AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana = await new_creator(client)
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]
    assert (await accept(client, ana, brand_id)).status_code == 200
    open_context = context_opener(app.state)
    async with open_context() as ctx:
        [job] = await take_pending_images(ctx, limit=1)
    delete_after_saving(app, ana, monkeypatch, files=1)
    with monkeypatch.context() as broken:
        broken.setattr(LocalFileStorage, "delete", in_use)
        await make_image(open_context, FakeImageGenerator(), app.state.storage, job)
    await the_list_has_them(app, database, settings, count=1)


async def in_use(_: LocalFileStorage, __: str) -> None:
    raise PermissionError("In use")


def delete_after_saving(
    app: FastAPI, creator: dict[str, str], monkeypatch: pytest.MonkeyPatch, *, files: int
) -> None:
    """HQ deletes the creator just after the last file is stored, and before it is recorded."""
    save, saved = LocalFileStorage.save, 0

    async def save_and_delete(self: LocalFileStorage, content: bytes) -> str:
        nonlocal saved
        location = await save(self, content)
        saved += 1
        if saved == files:
            await delete(app, creator)
        return location

    monkeypatch.setattr(LocalFileStorage, "save", save_and_delete)


async def the_list_has_them(
    app: FastAPI, database: Database, settings: Settings, *, count: int
) -> None:
    left = in_storage(settings)
    assert len(left) == count
    assert {row["location"] for row in await pending(database)} == left
    await deletion.remove_pending_files(context_opener(app.state), app.state.storage)
    assert (in_storage(settings), await pending(database)) == (set(), [])
