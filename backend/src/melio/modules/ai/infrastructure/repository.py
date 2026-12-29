"""Saves and loads conversations, messages and AI runs (task 2.9)."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any, assert_never
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.errors import NotFoundError
from melio.kernel.languages import Language
from melio.modules.ai.domain.conversation import (
    AiRun,
    CompleteMark,
    Conversation,
    RefusalMark,
    RunResult,
    StoredItem,
    StoredMessage,
)
from melio.modules.ai.infrastructure.tables import ConversationRecord, MessageRecord, RunRecord
from melio.modules.ai.ports import (
    ActionResult,
    ActionResults,
    AgentReply,
    CreatorMessage,
    SystemNote,
    TokenUsage,
)


class ConversationRepository:
    """Messages are only ever added: there is no way to change or remove one."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, conversation: Conversation) -> None:
        record = ConversationRecord(
            id=conversation.id,
            creator_id=conversation.creator_id,
            brand_id=conversation.brand_id,
            is_internal_test=conversation.is_internal_test,
            created_at=conversation.created_at,
        )
        _fill(record, conversation)
        self._session.add(record)
        await self._session.flush()

    async def save(self, conversation: Conversation) -> None:
        _fill(await self._record(conversation.id, conversation.creator_id), conversation)
        await self._session.flush()

    async def get(self, conversation_id: UUID, *, creator_id: UUID) -> Conversation:
        """Another creator's conversation is "not found", so nobody learns that it exists."""
        return _to_conversation(await self._record(conversation_id, creator_id))

    async def list_for_creator(self, creator_id: UUID) -> list[Conversation]:
        query = (
            select(ConversationRecord)
            .where(ConversationRecord.creator_id == creator_id)
            .order_by(ConversationRecord.id.desc())
        )
        return [_to_conversation(record) for record in await self._session.scalars(query)]

    async def of_brands(self, brand_ids: Iterable[UUID]) -> dict[UUID, Conversation]:
        """By brand, whoever they belong to. Never use it in a creator's request."""
        query = select(ConversationRecord).where(ConversationRecord.brand_id.in_(set(brand_ids)))
        return {
            record.brand_id: _to_conversation(record)
            for record in await self._session.scalars(query)
        }

    async def add_messages(
        self, conversation_id: UUID, items: Iterable[StoredItem], now: datetime
    ) -> None:
        last = await self._session.scalar(
            select(func.max(MessageRecord.position)).where(
                MessageRecord.conversation_id == conversation_id
            )
        )
        for position, item in enumerate(items, start=(last or 0) + 1):
            author, content = _to_stored(item)
            self._session.add(
                MessageRecord(
                    conversation_id=conversation_id,
                    position=position,
                    author=author,
                    content=content,
                    created_at=now,
                )
            )
        await self._session.flush()

    async def messages(self, conversation_id: UUID) -> list[StoredMessage]:
        query = (
            select(MessageRecord)
            .where(MessageRecord.conversation_id == conversation_id)
            .order_by(MessageRecord.position)
        )
        return [
            StoredMessage(
                id=record.id,
                position=record.position,
                item=_to_item(record.author, record.content),
                created_at=record.created_at,
            )
            for record in await self._session.scalars(query)
        ]

    async def add_run(self, run: AiRun) -> None:
        self._session.add(
            RunRecord(
                id=run.id,
                conversation_id=run.conversation_id,
                model=run.model,
                instructions_version=run.instructions_version,
                actions=list(run.actions),
                input_tokens=run.usage.input_tokens,
                cache_write_tokens=run.usage.cache_write_tokens,
                cache_read_tokens=run.usage.cache_read_tokens,
                output_tokens=run.usage.output_tokens,
                cost_micro_usd=run.cost_micro_usd,
                duration_ms=run.duration_ms,
                result=run.result.value,
                created_at=run.created_at,
            )
        )
        await self._session.flush()

    async def runs(self, conversation_id: UUID) -> list[AiRun]:
        query = (
            select(RunRecord)
            .where(RunRecord.conversation_id == conversation_id)
            .order_by(RunRecord.id)
        )
        return [_to_run(record) for record in await self._session.scalars(query)]

    async def total_cost_micro_usd(self, conversation_id: UUID) -> int:
        total = await self._session.scalar(
            select(func.sum(RunRecord.cost_micro_usd)).where(
                RunRecord.conversation_id == conversation_id
            )
        )
        return int(total or 0)

    async def costs_micro_usd(self) -> dict[UUID, int]:
        """Of every conversation with a run."""
        query = select(RunRecord.conversation_id, func.sum(RunRecord.cost_micro_usd)).group_by(
            RunRecord.conversation_id
        )
        return {one: int(cost) for one, cost in await self._session.execute(query)}

    async def delete_of_creator(self, creator_id: UUID) -> None:
        """The database removes their messages, runs and image jobs with them."""
        await self._session.execute(
            delete(ConversationRecord).where(ConversationRecord.creator_id == creator_id)
        )

    async def _record(self, conversation_id: UUID, creator_id: UUID) -> ConversationRecord:
        record = await self._session.get(ConversationRecord, conversation_id)
        if record is None or record.creator_id != creator_id:
            raise NotFoundError("This conversation does not exist", code="conversation_not_found")
        return record


def _fill(record: ConversationRecord, conversation: Conversation) -> None:
    # The creator, the brand and the internal mark never change.
    record.language = conversation.language.value if conversation.language else None
    record.started_at = conversation.started_at


def _to_conversation(record: ConversationRecord) -> Conversation:
    return Conversation(
        id=record.id,
        creator_id=record.creator_id,
        brand_id=record.brand_id,
        is_internal_test=record.is_internal_test,
        language=Language(record.language) if record.language is not None else None,
        started_at=record.started_at,
        created_at=record.created_at,
    )


def _to_stored(item: StoredItem) -> tuple[str, Any]:
    match item:
        case CreatorMessage(text, files):
            return "creator", {"text": text, "files": [str(file_id) for file_id in files]}
        case AgentReply(content, text, origin):
            blocks = [dict(block) for block in content]
            return "agent", {"text": text, "origin": origin, "content": blocks}
        case SystemNote(text):
            return "system", {"text": text}
        case ActionResults(results):
            return "actions", [
                {"call_id": r.call_id, "content": r.content, "is_error": r.is_error}
                for r in results
            ]
        case RefusalMark():
            return "refusal", {}
        case CompleteMark():
            return "complete", {}
        case _:
            assert_never(item)


def _to_item(author: str, content: Any) -> StoredItem:
    match author:
        case "creator":
            # Messages from before there were files do not have the list.
            attached = tuple(UUID(file_id) for file_id in content.get("files", ()))
            return CreatorMessage(content["text"], attached)
        case "agent":
            return AgentReply(
                tuple(content["content"]), text=content["text"], origin=content.get("origin", "")
            )
        case "system":
            return SystemNote(content["text"])
        case "actions":
            return ActionResults(tuple(ActionResult(**result) for result in content))
        case "refusal":
            return RefusalMark()
        case "complete":
            return CompleteMark()
        case _:
            raise ValueError(f"Unknown message author: {author}")


def _to_run(record: RunRecord) -> AiRun:
    return AiRun(
        id=record.id,
        conversation_id=record.conversation_id,
        model=record.model,
        instructions_version=record.instructions_version,
        actions=tuple(record.actions),
        usage=TokenUsage(
            input_tokens=record.input_tokens,
            cache_write_tokens=record.cache_write_tokens,
            cache_read_tokens=record.cache_read_tokens,
            output_tokens=record.output_tokens,
        ),
        cost_micro_usd=record.cost_micro_usd,
        duration_ms=record.duration_ms,
        result=RunResult(record.result),
        created_at=record.created_at,
    )
