"""The background worker, which survives a restart (task 5.5)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid7

import pytest
from fastapi import FastAPI

from melio import main, worker
from melio.infra.context import Context, OpenContext
from melio.infra.database import Database
from melio.infra.settings import Settings
from melio.modules import ai
from melio.modules.ai.domain.images import ImageJob, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from tests.integration.test_conversation_repository import add as add_conversation
from tests.integration.test_image_job_repository import job


async def add_jobs(database: Database, count: int = 1) -> list[ImageJob]:
    conversation = await add_conversation(database)
    jobs = [job(conversation) for _ in range(count)]
    async with database.transaction() as session:
        await ImageJobRepository(session).add(jobs)
    return jobs


async def saved(database: Database, made: ImageJob) -> ImageJob:
    async with database.transaction() as session:
        return await ImageJobRepository(session).get(made.id, brand_id=made.brand_id)


async def finish(open_context: OpenContext, _: object, __: object, made: ImageJob) -> None:
    async with open_context() as ctx:
        made.succeed(uuid7(), cost_micro_usd=1)
        await ImageJobRepository(ctx.session).save(made)


async def until(database: Database, jobs: list[ImageJob], *statuses: ImageStatus) -> list[ImageJob]:
    """Waits for the jobs to end like this, in this order."""
    async with asyncio.timeout(5):
        while True:
            found = [await saved(database, one) for one in jobs]
            if [one.status for one in found] == list(statuses):
                return found
            await asyncio.sleep(0.01)


@asynccontextmanager
async def running(settings: Settings) -> AsyncIterator[FastAPI]:
    """The whole application, from its start to its stop."""
    app = main.create_app(settings)
    async with app.router.lifespan_context(app):
        yield app


async def test_a_restart_loses_nothing(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = await add_jobs(database, 2)
    started = asyncio.Event()

    async def never_ends(*_: object) -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(worker, "CLOSE_WAIT", 0.01)
    monkeypatch.setattr(worker, "AT_ONCE", 1)  # the second job is still pending
    monkeypatch.setattr(main, "make_image", never_ends)
    async with running(settings):
        async with asyncio.timeout(5):
            await started.wait()
    halfway = [await saved(database, one) for one in jobs]
    assert [one.status for one in halfway] == [ImageStatus.RUNNING, ImageStatus.PENDING]

    monkeypatch.setattr(main, "make_image", finish)
    async with running(settings):
        done = await until(database, jobs, *[ImageStatus.SUCCEEDED] * 2)
    assert [one.attempts for one in done] == [2, 1]  # the interrupted attempt counts


async def test_an_image_can_finish_while_the_application_stops(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = await add_jobs(database)
    started = asyncio.Event()

    async def slow(open_context: OpenContext, _: object, __: object, made: ImageJob) -> None:
        started.set()
        await asyncio.sleep(0.1)
        await finish(open_context, None, None, made)

    monkeypatch.setattr(main, "make_image", slow)
    async with running(settings):
        async with asyncio.timeout(5):
            await started.wait()
    assert (await saved(database, jobs[0])).status is ImageStatus.SUCCEEDED


async def test_a_few_at_a_time(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = await add_jobs(database, 7)
    busy = most = 0

    async def count(open_context: OpenContext, _: object, __: object, made: ImageJob) -> None:
        nonlocal busy, most
        busy += 1
        most = max(most, busy)
        await asyncio.sleep(0.02)
        busy -= 1
        await finish(open_context, None, None, made)

    monkeypatch.setattr(main, "make_image", count)
    # Much less than the pause: when an image ends, the next one starts at once.
    async with running(settings), asyncio.timeout(1.5):
        await until(database, jobs, *[ImageStatus.SUCCEEDED] * 7)
    assert most == worker.AT_ONCE == 3


async def test_a_crash_only_fails_its_image(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = await add_jobs(database, 2)

    async def crash(open_context: OpenContext, _: object, __: object, made: ImageJob) -> None:
        if made.id == jobs[0].id:
            raise RuntimeError("Unexpected")
        await finish(open_context, None, None, made)

    monkeypatch.setattr(main, "make_image", crash)
    async with running(settings):
        [failed, _] = await until(database, jobs, ImageStatus.FAILED, ImageStatus.SUCCEEDED)
    assert failed.error == "internal_error"


async def test_a_failure_is_saved_when_the_database_is_free_again(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise the creator would see the image as pending, and could not retry it."""
    jobs = await add_jobs(database)
    fail, tries = ai.fail_image, 0

    async def crash(*_: object) -> None:
        raise OSError("database is locked")

    async def busy_twice(ctx: Context, job: ImageJob, error: str) -> None:
        nonlocal tries
        tries += 1
        if tries <= 2:
            raise OSError("database is locked")
        await fail(ctx, job, error)

    monkeypatch.setattr(main, "make_image", crash)
    monkeypatch.setattr(ai, "fail_image", busy_twice)
    monkeypatch.setattr(worker, "PAUSE", 0.01)
    async with running(settings):
        [failed] = await until(database, jobs, ImageStatus.FAILED)
    assert (failed.error, tries) == ("internal_error", 3)


async def test_a_new_job_starts_at_once_and_a_busy_database_does_not_stop_it(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "make_image", finish)
    take, looks = ai.take_pending_images, 0

    async def fails_first(ctx: Context, *, limit: int) -> list[ImageJob]:
        nonlocal looks
        looks += 1
        if looks == 1:
            raise OSError("database is locked")
        return await take(ctx, limit=limit)

    monkeypatch.setattr(ai, "take_pending_images", fails_first)
    monkeypatch.setattr(worker, "PAUSE", 60)
    async with running(settings) as application:
        jobs = await add_jobs(database)
        async with asyncio.timeout(5):
            while looks == 0:  # noqa: ASYNC110 - the worker has no event for this
                await asyncio.sleep(0.01)
        application.state.worker.wake()
        await until(database, jobs, ImageStatus.SUCCEEDED)


async def test_the_worker_on_its_own(
    app: FastAPI, database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "make_image", finish)
    apart = settings.model_copy(update={"worker_in_api": False})
    jobs = await add_jobs(database)
    async with running(apart):
        await asyncio.sleep(0.1)
        assert (await saved(database, jobs[0])).status is ImageStatus.PENDING

        stop = asyncio.Event()
        alone = asyncio.create_task(main.work_until(apart, stop))
        await until(database, jobs, ImageStatus.SUCCEEDED)
        stop.set()
        await alone


def test_two_workers_are_refused(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with pytest.raises(SystemExit, match="MELIO_WORKER_IN_API=false"):
        main.run_worker()
