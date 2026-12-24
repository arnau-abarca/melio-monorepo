"""Conversations, messages and AI runs are saved and read back unchanged (task 2.9)."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from melio.infra.database import Database
from melio.kernel.errors import NotFoundError
from melio.kernel.languages import Language
from melio.modules.ai import (
    ActionResult,
    ActionResults,
    AgentReply,
    CreatorMessage,
    HistoryItem,
    SystemNote,
    TokenUsage,
)
from melio.modules.ai.domain.conversation import AiRun, Conversation, RunResult
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.infrastructure.tables import ConversationRecord, MessageRecord, RunRecord

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)


async def add(
    database: Database, creator_id: UUID | None = None, brand_id: UUID | None = None
) -> Conversation:
    conversation = Conversation(
        id=uuid7(),
        creator_id=creator_id or uuid7(),
        brand_id=brand_id or uuid7(),
        is_internal_test=True,
        created_at=NOW,
    )
    async with database.transaction() as session:
        await ConversationRepository(session).add(conversation)
    return conversation


def run_for(conversation: Conversation) -> AiRun:
    return AiRun(
        id=uuid7(),
        conversation_id=conversation.id,
        model="claude-opus-5-5",
        instructions_version="brand_builder_v1",
        actions=("save_restaurant_concept",),
        usage=TokenUsage(
            input_tokens=4, cache_write_tokens=1404, cache_read_tokens=7, output_tokens=73
        ),
        cost_micro_usd=8496,
        duration_ms=1800,
        result=RunResult.COMPLETED,
        created_at=NOW,
    )


async def test_save_and_read_a_conversation(database: Database) -> None:
    conversation = await add(database)
    async with database.transaction() as session:
        repository = ConversationRepository(session)
        found = await repository.get(conversation.id, creator_id=conversation.creator_id)
        assert found == conversation
        assert (found.language, found.started_at) == (None, None)
        found.language, found.started_at = Language.CATALAN, LATER
        await repository.save(found)
    async with database.transaction() as session:
        repository = ConversationRepository(session)
        assert await repository.get(conversation.id, creator_id=conversation.creator_id) == found


async def test_another_creators_conversation_is_not_found(database: Database) -> None:
    conversation = await add(database)
    async with database.transaction() as session:
        repository = ConversationRepository(session)
        with pytest.raises(NotFoundError):
            await repository.get(conversation.id, creator_id=uuid7())
        with pytest.raises(NotFoundError):
            await repository.get(uuid7(), creator_id=conversation.creator_id)


async def test_list_only_the_creators_conversations(database: Database) -> None:
    ana = uuid7()
    first, second = await add(database, ana), await add(database, ana)
    await add(database)
    async with database.transaction() as session:
        assert await ConversationRepository(session).list_for_creator(ana) == [second, first]


async def test_a_brand_has_only_one_conversation(database: Database) -> None:
    conversation = await add(database)
    with pytest.raises(IntegrityError):
        await add(database, brand_id=conversation.brand_id)


async def test_messages_keep_their_order_and_exact_content(database: Database) -> None:
    conversation, other = await add(database), await add(database)
    # Keys out of alphabetical order, private thinking and special characters.
    blocks = (
        {"type": "thinking", "thinking": "", "signature": "Zm9v/+=="},
        {"type": "text", "text": "  Què tal? 🌮\n"},
        {"type": "tool_use", "id": "t1", "name": "save", "input": {"z": 1.0, "a": None}},
    )
    first: list[HistoryItem] = [CreatorMessage("a Greek place\n"), SystemNote("City: Vic")]
    second: list[HistoryItem] = [
        AgentReply(blocks, text="  Què tal? 🌮\n", origin="abc"),
        ActionResults((ActionResult("t1", "Saved"), ActionResult("t2", "Wrong", is_error=True))),
    ]
    async with database.transaction() as session:
        await ConversationRepository(session).add_messages(conversation.id, first, NOW)
    async with database.transaction() as session:
        repository = ConversationRepository(session)
        await repository.add_messages(other.id, [CreatorMessage("Hola")], NOW)
        await repository.add_messages(conversation.id, second, LATER)
    async with database.transaction() as session:
        found = await ConversationRepository(session).messages(conversation.id)
    assert [m.item for m in found] == first + second
    assert [m.position for m in found] == [1, 2, 3, 4]
    assert [m.created_at for m in found] == [NOW, NOW, LATER, LATER]
    reply = found[2].item
    assert isinstance(reply, AgentReply)
    assert json.dumps(reply.content) == json.dumps(blocks)  # the same key order too


async def test_save_and_read_runs(database: Database) -> None:
    conversation = await add(database)
    runs = [run_for(conversation), run_for(conversation)]
    async with database.transaction() as session:
        for run in runs:
            await ConversationRepository(session).add_run(run)
    async with database.transaction() as session:
        assert await ConversationRepository(session).runs(conversation.id) == runs


async def test_deleting_a_conversation_removes_its_messages_and_runs(database: Database) -> None:
    conversation = await add(database)
    async with database.transaction() as session:
        repository = ConversationRepository(session)
        await repository.add_messages(conversation.id, [CreatorMessage("Hola")], NOW)
        await repository.add_run(run_for(conversation))
    async with database.transaction() as session:
        await session.execute(
            delete(ConversationRecord).where(ConversationRecord.id == conversation.id)
        )
    async with database.transaction() as session:
        assert (await session.scalars(select(MessageRecord))).all() == []
        assert (await session.scalars(select(RunRecord))).all() == []
