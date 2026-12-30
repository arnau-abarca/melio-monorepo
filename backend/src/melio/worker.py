"""The background worker: makes images while the creator keeps chatting (task 5.5, ADR 0004).
It also removes the files of deleted creators (task 7.2), and once a day it deletes the creators
with no activity for 12 months (task 7.5).

The jobs are in the database, so a restart never loses one. It knows nothing about the API: it
starts together with it for now, and can also run on its own (`uv run melio-worker`). Only one
worker can run at a time, because when it starts it takes over the unfinished jobs.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

import structlog

from melio.infra.context import OpenContext
from melio.modules import ai

logger = structlog.get_logger("melio.worker")

AT_ONCE = 3  # images, so as not to reach the limits of the provider
PAUSE = 2.0  # seconds between looks at the database, if nobody calls `wake`
DAY = 24 * 60 * 60.0  # seconds between looks for inactive creators
DAILY_RETRY = 10 * 60.0  # seconds, if it could not look
SAVE_TRIES = 5  # to save that an image crashed, with a pause between them
CLOSE_WAIT = 10.0  # seconds for images to finish when the worker stops


class Worker:
    """`make` finishes a job and saves how it ended. If it crashes, the job is marked as failed.
    `remove_files` removes the files that are waiting for it, and `delete_inactive` deletes the
    creators whose time is over."""

    def __init__(
        self,
        open_context: OpenContext,
        make: Callable[[ai.ImageJob], Awaitable[None]],
        remove_files: Callable[[], Awaitable[None]],
        delete_inactive: Callable[[], Awaitable[None]],
    ) -> None:
        self._open_context = open_context
        self._make = make
        self._remove_files = remove_files
        self._delete_inactive = delete_inactive
        self._wake = asyncio.Event()
        self._loops: list[asyncio.Task[None]] = []
        self._tasks: set[asyncio.Task[None]] = set()

    async def start(self) -> None:
        async with self._open_context() as ctx:
            unfinished = await ai.requeue_unfinished_images(ctx)
        if unfinished:
            logger.info("images_resumed", count=unfinished)
        # Apart, so that a slow storage does not hold up the images.
        self._loops = [
            asyncio.create_task(loop) for loop in (self._run(), self._tidy(), self._daily())
        ]

    def wake(self) -> None:
        """There is something new to do. Without this it is noticed a little later."""
        self._wake.set()

    async def close(self) -> None:
        """Lets images finish, and then cancels the rest. They are made again after a restart."""
        for loop in self._loops:
            loop.cancel()
        await asyncio.gather(*self._loops, return_exceptions=True)
        if self._tasks:
            _, unfinished = await asyncio.wait(self._tasks, timeout=CLOSE_WAIT)
            for task in unfinished:
                task.cancel()
            await asyncio.gather(*unfinished, return_exceptions=True)

    async def _run(self) -> None:
        while True:
            self._wake.clear()
            await self._take()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), PAUSE)

    async def _tidy(self) -> None:
        while True:
            try:
                await self._remove_files()
            except Exception as error:
                # Such as a busy database. What is left stays in it.
                logger.error("removal_failed", error=type(error).__name__)
            await asyncio.sleep(PAUSE)

    async def _daily(self) -> None:
        while True:
            pause = DAY
            try:
                await self._delete_inactive()
            except Exception as error:
                logger.error("daily_failed", error=type(error).__name__)
                pause = DAILY_RETRY
            await asyncio.sleep(pause)

    async def _take(self) -> None:
        free = AT_ONCE - len(self._tasks)
        if free == 0:
            return
        try:
            async with self._open_context() as ctx:
                jobs = await ai.take_pending_images(ctx, limit=free)
        except Exception as error:
            # Such as a busy database. It tries again after the pause.
            logger.error("worker_failed", error=type(error).__name__)
            return
        for job in jobs:
            task = asyncio.create_task(self._do(job))
            self._tasks.add(task)
            task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        self.wake()  # there is room for another one

    async def _do(self, job: ai.ImageJob) -> None:
        try:
            await self._make(job)
        except Exception as error:
            logger.error("image_crashed", error=type(error).__name__, job_id=str(job.id))
            await self._save_crash(job)

    async def _save_crash(self, job: ai.ImageJob) -> None:
        """Tries a few times, because what made it crash can be a busy database."""
        for left in reversed(range(SAVE_TRIES)):
            try:
                async with self._open_context() as ctx:
                    await ai.fail_image(ctx, job, "internal_error")
                return
            except Exception as error:
                # After the last one it stays as running, and is made again after a restart.
                logger.error("image_not_saved", error=type(error).__name__, job_id=str(job.id))
            if left:
                await asyncio.sleep(PAUSE)
