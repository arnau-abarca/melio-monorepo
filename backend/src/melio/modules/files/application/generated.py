"""Images that Melio made for a creator (task 5.8). They download them like their own files."""

from uuid import UUID

from melio.infra.context import Context
from melio.modules.files.domain.file import CreatorFile, FileType, ReadAs, tidy_name
from melio.modules.files.infrastructure.repository import FileRepository


async def add_generated_image(
    ctx: Context,
    *,
    name: str,
    type: FileType,
    size: int,
    location: str,
    conversation_id: UUID,
    creator_id: UUID,
) -> CreatorFile:
    """Only the record: the image is already in the storage, at `location`.

    It is not one of the files that the creator attached, so it does not count towards their
    limit, and the agent does not get it with them.
    """
    file = CreatorFile(
        id=ctx.ids.new_id(),
        creator_id=creator_id,
        conversation_id=conversation_id,
        name=tidy_name(name),
        type=type,
        size=size,
        location=location,
        read_as=ReadAs.IMAGE,
        problem=None,
        text=None,
        text_is_cut=False,
        is_generated=True,
        rights_confirmed_at=None,
        created_at=ctx.clock.now(),
    )
    await FileRepository(ctx.session).add(file)
    return file
