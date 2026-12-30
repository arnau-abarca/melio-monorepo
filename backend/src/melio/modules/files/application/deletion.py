"""Removes the files of a creator who is deleted (tasks 7.1 and 7.2), and those that could not be
recorded.

The records go in the transaction that deletes the creator. The contents are not in the
database, so they go right afterwards: if that transaction is undone, no file is missing.
"""

from datetime import timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from melio.infra.context import OpenContext
from melio.infra.events import EventBus
from melio.kernel.events import DomainEvent
from melio.modules.files.infrastructure.repository import FileRepository
from melio.modules.files.ports import FileStorage

logger = structlog.get_logger("melio.files")

RETRY_AFTER = timedelta(minutes=1)


async def _delete(session: AsyncSession, event: DomainEvent) -> None:
    if event.creator_id is not None:
        await FileRepository(session).delete_of_creator(event.creator_id, event.occurred_at)


def register_subscribers(events: EventBus) -> None:
    events.subscribe("CreatorDeletionRequested", _delete)


async def remove_unrecorded(
    open_context: OpenContext, storage: FileStorage, *locations: str
) -> None:
    """Contents that were stored but have no record, such as when their creator was deleted
    meanwhile. What cannot be removed now is left as pending, or nobody would ever find it.

    It is called while handling another error, so it never raises its own.
    """
    failed = list[str]()
    for location in locations:
        try:
            await storage.delete(location)
        except Exception as error:
            logger.error("file_not_removed", error=type(error).__name__)
            failed.append(location)
    if not failed:
        return
    try:
        async with open_context() as ctx:
            await FileRepository(ctx.session).add_removals(failed, ctx.clock.now())
    except Exception as error:
        # The name in the storage says nothing about whose it is, and it is the only way to find it.
        logger.error("file_left_behind", error=type(error).__name__, locations=failed)


async def remove_pending_files(open_context: OpenContext, storage: FileStorage) -> None:
    """The worker calls it all the time. What cannot be removed is tried again until it can.

    What is left is in the database, so a restart forgets nothing. Removing something twice does
    no harm.
    """
    async with open_context() as ctx:
        locations = await FileRepository(ctx.session).removals_due(ctx.clock.now())
    if not locations:
        return
    removed, failed = list[str](), list[str]()
    for location in locations:
        try:
            await storage.delete(location)
            removed.append(location)
        except Exception as error:
            logger.error("file_not_removed", error=type(error).__name__)
            failed.append(location)
    async with open_context() as ctx:
        repository = FileRepository(ctx.session)
        await repository.finish_removals(removed)
        await repository.postpone_removals(failed, ctx.clock.now() + RETRY_AFTER)
    logger.info("files_removed", count=len(removed), failed=len(failed))
