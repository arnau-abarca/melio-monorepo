"""Saves and loads the records of files (task 4.2)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.errors import NotFoundError
from melio.modules.files.domain.file import CreatorFile, FileType, Problem, ReadAs
from melio.modules.files.infrastructure.tables import FileRecord


class FileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, file: CreatorFile) -> None:
        self._session.add(
            FileRecord(
                id=file.id,
                creator_id=file.creator_id,
                conversation_id=file.conversation_id,
                name=file.name,
                type=file.type.value,
                size=file.size,
                location=file.location,
                copy_location=file.copy_location,
                read_as=file.read_as.value if file.read_as else None,
                problem=file.problem.value if file.problem else None,
                text=file.text,
                text_is_cut=file.text_is_cut,
                is_generated=file.is_generated,
                rights_confirmed_at=file.rights_confirmed_at,
                created_at=file.created_at,
            )
        )
        await self._session.flush()

    async def get(self, file_id: UUID, *, creator_id: UUID) -> CreatorFile:
        """Another creator's file is "not found", so nobody learns that it exists."""
        record = await self._session.get(FileRecord, file_id)
        if record is None or record.creator_id != creator_id:
            raise NotFoundError("This file does not exist", code="file_not_found")
        return _to_file(record)

    async def attached_to(self, conversation_id: UUID, *, creator_id: UUID) -> list[CreatorFile]:
        """In the order in which they were attached. Generated images are not among them."""
        query = (
            select(FileRecord)
            .where(
                FileRecord.conversation_id == conversation_id,
                FileRecord.creator_id == creator_id,
                FileRecord.is_generated.is_(False),
            )
            .order_by(FileRecord.id)
        )
        return [_to_file(record) for record in await self._session.scalars(query)]


def _to_file(record: FileRecord) -> CreatorFile:
    return CreatorFile(
        id=record.id,
        creator_id=record.creator_id,
        conversation_id=record.conversation_id,
        name=record.name,
        type=FileType(record.type),
        size=record.size,
        location=record.location,
        copy_location=record.copy_location,
        read_as=ReadAs(record.read_as) if record.read_as is not None else None,
        problem=Problem(record.problem) if record.problem is not None else None,
        text=record.text,
        text_is_cut=record.text_is_cut,
        is_generated=record.is_generated,
        rights_confirmed_at=record.rights_confirmed_at,
        created_at=record.created_at,
    )
