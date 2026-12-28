"""Image jobs are saved and read back unchanged (task 5.4)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from melio.infra.database import Database
from melio.kernel.errors import NotFoundError
from melio.modules.ai.domain.conversation import Conversation
from melio.modules.ai.domain.images import ImageJob, ImageKind, ImageStatus
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.infrastructure.tables import ConversationRecord
from tests.integration.test_conversation_repository import add as add_conversation

NOW = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def job(
    conversation: Conversation, kind: ImageKind = ImageKind.LOGO, dish_id: UUID | None = None
) -> ImageJob:
    return ImageJob(
        id=uuid7(),
        conversation_id=conversation.id,
        brand_id=conversation.brand_id,
        kind=kind,
        dish_id=dish_id,
        created_at=NOW,
    )


async def test_save_and_read_jobs(database: Database) -> None:
    conversation = await add_conversation(database)
    logo, dish = job(conversation), job(conversation, ImageKind.DISH, uuid7())
    async with database.transaction() as session:
        await ImageJobRepository(session).add([logo, dish])
    logo.start()
    logo.succeed(uuid7(), cost_micro_usd=49_000)
    dish.start()
    dish.fail("image_refused", cost_micro_usd=100)
    async with database.transaction() as session:
        for changed in (logo, dish):
            await ImageJobRepository(session).save(changed)
    async with database.transaction() as session:
        repository = ImageJobRepository(session)
        assert await repository.of_brand(conversation.brand_id) == [logo, dish]
        assert await repository.get(dish.id, brand_id=conversation.brand_id) == dish


async def test_the_image_of_another_brand_is_not_found(database: Database) -> None:
    conversation, other = await add_conversation(database), await add_conversation(database)
    logo = job(conversation)
    async with database.transaction() as session:
        repository = ImageJobRepository(session)
        await repository.add([logo])
        assert await repository.of_brand(other.brand_id) == []
        for job_id, brand_id in ((logo.id, other.brand_id), (uuid7(), conversation.brand_id)):
            with pytest.raises(NotFoundError) as error:
                await repository.get(job_id, brand_id=brand_id)
            assert error.value.code == "image_not_found"


async def test_pending_jobs_of_all_brands_oldest_first(database: Database) -> None:
    first, second = await add_conversation(database), await add_conversation(database)
    jobs = [job(first), job(second), job(first, ImageKind.MAIN), job(second, ImageKind.MAIN)]
    jobs[0].start()
    async with database.transaction() as session:
        repository = ImageJobRepository(session)
        await repository.add(reversed(jobs))
        assert await repository.with_status(ImageStatus.PENDING) == jobs[1:]
        assert await repository.with_status(ImageStatus.PENDING, limit=2) == jobs[1:3]
        assert await repository.with_status(ImageStatus.RUNNING) == jobs[:1]


async def test_jobs_belong_to_a_conversation(database: Database) -> None:
    conversation = await add_conversation(database)
    async with database.transaction() as session:
        await ImageJobRepository(session).add([job(conversation)])
    async with database.transaction() as session:
        await session.execute(delete(ConversationRecord))
    async with database.transaction() as session:
        assert await ImageJobRepository(session).of_brand(conversation.brand_id) == []
    with pytest.raises(IntegrityError):
        async with database.transaction() as session:
            await ImageJobRepository(session).add([job(conversation)])
