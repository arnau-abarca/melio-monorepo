"""Saves and loads the records of files (task 4.2), and what is left to remove (task 7.2)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.errors import NotFoundError
from melio.modules.files.domain.file import CreatorFile, FileType, Problem, ReadAs
from melio.modules.files.infrastructure.tables import FileRecord, PendingRemovalRecord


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
        file = await self.get_for_hq(file_id)
        if file.creator_id != creator_id:
            raise _not_found()
        return file

    async def get_for_hq(self, file_id: UUID) -> CreatorFile:
        """Whoever it belongs to. Never use it alone in a creator's request."""
        record = await self._session.get(FileRecord, file_id)
        if record is None:
            raise _not_found()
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

    async def delete_of_creator(self, creator_id: UUID, now: datetime) -> None:
        """Only the records. Their contents are left as pending, to be removed afterwards."""
        query = select(FileRecord.location, FileRecord.copy_location).where(
            FileRecord.creator_id == creator_id
        )
        found = (await self._session.execute(query)).all()
        await self.add_removals([location for both in found for location in both if location], now)
        await self._session.execute(delete(FileRecord).where(FileRecord.creator_id == creator_id))

    async def add_removals(self, locations: list[str], now: datetime) -> None:
        for location in locations:
            self._session.add(PendingRemovalRecord(location=location, next_try_at=now))
        await self._session.flush()

    async def removals_due(self, now: datetime) -> list[str]:
        """The locations of the contents to remove now."""
        query = (
            select(PendingRemovalRecord.location)
            .where(PendingRemovalRecord.next_try_at <= now)
            .order_by(PendingRemovalRecord.id)
        )
        return list(await self._session.scalars(query))

    async def finish_removals(self, locations: list[str]) -> None:
        await self._session.execute(
            delete(PendingRemovalRecord).where(PendingRemovalRecord.location.in_(locations))
        )

    async def postpone_removals(self, locations: list[str], until: datetime) -> None:
        await self._session.execute(
            update(PendingRemovalRecord)
            .where(PendingRemovalRecord.location.in_(locations))
            .values(next_try_at=until)
        )


def _not_found() -> NotFoundError:
    return NotFoundError("This file does not exist", code="file_not_found")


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
