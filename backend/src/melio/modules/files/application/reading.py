"""Finding files and reading their contents (tasks 4.5 and 4.7)."""

from uuid import UUID

from melio.infra.context import Context
from melio.modules.files.domain.file import CreatorFile, ReadAs
from melio.modules.files.infrastructure.repository import FileRepository
from melio.modules.files.ports import FileStorage


async def get_file(ctx: Context, file_id: UUID, *, creator_id: UUID) -> CreatorFile:
    return await FileRepository(ctx.session).get(file_id, creator_id=creator_id)


async def list_files(ctx: Context, conversation_id: UUID, *, creator_id: UUID) -> list[CreatorFile]:
    """In the order in which they were attached: the first is file 1 for the agent."""
    return await FileRepository(ctx.session).of_conversation(conversation_id, creator_id=creator_id)


async def read_for_agent(storage: FileStorage, file: CreatorFile) -> bytes | None:
    """The smaller copy of an image or the whole PDF. The rest is read from `text`."""
    if file.read_as is ReadAs.IMAGE and file.copy_location is not None:
        return await storage.read(file.copy_location)
    if file.read_as is ReadAs.PDF:
        return await storage.read(file.location)
    return None
