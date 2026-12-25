"""Runs agent turns in the background, one at a time per conversation (task 2.16).

A turn does not depend on the connection: if the creator closes the page, it still finishes
and is saved (FR-10). Which conversations are busy is kept in memory, which is enough while
there is a single server process (deviation D2) and leaves nothing blocked after a restart.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

import structlog

from melio.infra.context import Context
from melio.kernel.errors import ConflictError
from melio.modules.ai.agent import (
    Agent,
    TurnDone,
    TurnEvent,
    TurnFailed,
    add_creator_message,
    prepare_retry,
)
from melio.modules.ai.infrastructure.repository import ConversationRepository

logger = structlog.get_logger("melio.agent")

_UNFINISHED = TurnFailed("internal_error", "Something went wrong on our side")


class TurnRunner:
    def __init__(self, agent: Agent) -> None:
        self._agent = agent
        self._busy: set[UUID] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    def is_replying(self, conversation_id: UUID) -> bool:
        return conversation_id in self._busy

    async def send_message(
        self, conversation_id: UUID, text: str, *, creator_id: UUID
    ) -> AsyncIterator[TurnEvent]:
        """Saves the message and starts the reply. What it returns can be left unread."""

        async def prepare(ctx: Context) -> None:
            await add_creator_message(ctx, conversation_id, text, creator_id=creator_id)

        return await self._begin(conversation_id, creator_id, prepare)

    async def retry(self, conversation_id: UUID, *, creator_id: UUID) -> AsyncIterator[TurnEvent]:
        """Answers the last message again after a failure (C7)."""

        async def prepare(ctx: Context) -> None:
            await prepare_retry(ctx, conversation_id, creator_id=creator_id)

        return await self._begin(conversation_id, creator_id, prepare)

    async def _begin(
        self,
        conversation_id: UUID,
        creator_id: UUID,
        prepare: Callable[[Context], Awaitable[None]],
    ) -> AsyncIterator[TurnEvent]:
        reserved = False
        try:
            async with self._agent.open_context() as ctx:
                # First whose it is, so nobody learns that another creator's is busy.
                await ConversationRepository(ctx.session).get(
                    conversation_id, creator_id=creator_id
                )
                if conversation_id in self._busy:
                    raise ConflictError(
                        "The assistant is still answering the previous message",
                        code="reply_in_progress",
                    )
                self._busy.add(conversation_id)
                reserved = True
                await prepare(ctx)
        except BaseException:
            if reserved:
                self._busy.discard(conversation_id)
            raise
        return self._start(conversation_id, creator_id)

    def _start(self, conversation_id: UUID, creator_id: UUID) -> AsyncIterator[TurnEvent]:
        events: asyncio.Queue[TurnEvent] = asyncio.Queue()
        task = asyncio.create_task(self._run(conversation_id, creator_id, events))
        self._tasks.add(task)  # otherwise Python could discard a task that nobody waits for
        task.add_done_callback(self._tasks.discard)
        return _read(events)

    async def _run(
        self, conversation_id: UUID, creator_id: UUID, events: asyncio.Queue[TurnEvent]
    ) -> None:
        ending: TurnDone | TurnFailed = _UNFINISHED
        try:
            async for event in self._agent.answer(conversation_id, creator_id=creator_id):
                if isinstance(event, TurnDone | TurnFailed):
                    ending = event
                else:
                    events.put_nowait(event)
        except Exception as error:
            # `answer` handles its own failures, so this should never happen.
            logger.error("turn_crashed", error=type(error).__name__)
        finally:
            # Free it before saying that it ended: the next message may arrive at once.
            self._busy.discard(conversation_id)
            events.put_nowait(ending)

    async def close(self, wait: float = 10.0) -> None:
        """Lets turns finish when the server stops, and then cancels the rest.

        The message of a cancelled turn stays saved, without a reply.
        """
        if not self._tasks:
            return
        _, unfinished = await asyncio.wait(self._tasks, timeout=wait)
        for task in unfinished:
            task.cancel()
        await asyncio.gather(*unfinished, return_exceptions=True)


async def _read(events: asyncio.Queue[TurnEvent]) -> AsyncIterator[TurnEvent]:
    while True:
        event = await events.get()
        yield event
        if isinstance(event, TurnDone | TurnFailed):
            return
