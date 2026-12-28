"""At most 40 images in a conversation, without counting failed ones (task 5.9, FR-25)."""

from uuid import uuid7

import pytest

from melio.infra.database import Database
from melio.kernel.errors import ConflictError
from melio.kernel.ids import Uuid7IdGenerator
from melio.modules.ai.application.images import (
    LOGO_OPTIONS,
    ask_for_images,
    check_room_for_images,
)
from melio.modules.ai.domain.conversation import Conversation
from melio.modules.ai.domain.images import MAX_IMAGES, ImageKind, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.brands.domain.menu import MAX_DISHES
from tests.integration.test_conversation_repository import add as add_conversation
from tests.integration.test_image_job_repository import NOW, job


async def add_images(
    database: Database, conversation: Conversation, count: int, status: ImageStatus
) -> None:
    jobs = [job(conversation) for _ in range(count)]
    for one in jobs:
        if status is not ImageStatus.PENDING:
            one.start()
        if status is ImageStatus.SUCCEEDED:
            one.succeed(uuid7(), cost_micro_usd=1)
        if status is ImageStatus.FAILED:
            one.fail("image_unavailable", cost_micro_usd=1)
    async with database.transaction() as session:
        await ImageJobRepository(session).add(jobs)


async def ask(database: Database, conversation: Conversation, count: int = 1) -> None:
    async with database.transaction() as session:
        wanted = [(ImageKind.MAIN, None)] * count
        await ask_for_images(session, Uuid7IdGenerator(), conversation, wanted, NOW)


async def count(database: Database, conversation: Conversation) -> int:
    async with database.transaction() as session:
        return await ImageJobRepository(session).count(conversation.id)


async def test_39_40_and_41_images(database: Database) -> None:
    conversation = await add_conversation(database)
    await add_images(database, conversation, 38, ImageStatus.SUCCEEDED)
    await ask(database, conversation)
    assert await count(database, conversation) == 39
    await ask(database, conversation)
    assert await count(database, conversation) == 40
    with pytest.raises(ConflictError) as caught:
        await ask(database, conversation)
    assert caught.value.code == "too_many_images"
    assert caught.value.details == {"max_images": 40, "left": 0}
    assert await count(database, conversation) == 40

    await ask(database, await add_conversation(database))  # another one has its own limit


async def test_failed_images_do_not_count(database: Database) -> None:
    conversation = await add_conversation(database)
    await add_images(database, conversation, 45, ImageStatus.FAILED)
    await add_images(database, conversation, 39, ImageStatus.SUCCEEDED)
    # Retrying a failed one takes a place, like a new one.
    async with database.transaction() as session:
        await check_room_for_images(session, conversation.id, 1)
        with pytest.raises(ConflictError):
            await check_room_for_images(session, conversation.id, 2)
    await ask(database, conversation)
    assert await count(database, conversation) == 40


async def test_images_on_their_way_count(database: Database) -> None:
    """Otherwise asking quickly many times would go past the limit."""
    conversation = await add_conversation(database)
    await add_images(database, conversation, 20, ImageStatus.PENDING)
    await add_images(database, conversation, 20, ImageStatus.RUNNING)
    with pytest.raises(ConflictError):
        await ask(database, conversation)


async def test_either_all_fit_or_none_is_added(database: Database) -> None:
    conversation = await add_conversation(database)
    await add_images(database, conversation, 38, ImageStatus.SUCCEEDED)
    with pytest.raises(ConflictError) as caught:
        await ask(database, conversation, 3)
    assert caught.value.details["left"] == 2
    assert await count(database, conversation) == 38


def test_the_first_images_always_fit() -> None:
    """So the limit never stops a creator from accepting the concept."""
    assert LOGO_OPTIONS + 2 + MAX_DISHES < MAX_IMAGES
