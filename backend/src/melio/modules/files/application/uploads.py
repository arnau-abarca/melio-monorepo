"""Attaching a file to a conversation (tasks 4.3 to 4.5, FR-13 and FR-15).

In three steps, so that no transaction is open while a file is read or stored.
"""

from dataclasses import dataclass
from uuid import UUID

from melio.infra.context import Context, OpenContext
from melio.modules.files.application.deletion import remove_unrecorded
from melio.modules.files.domain.file import (
    CreatorFile,
    FileType,
    Prepared,
    check_rights,
    check_room,
    check_size,
    tidy_name,
    whole_or_text,
)
from melio.modules.files.infrastructure.contents import detect_type, prepare
from melio.modules.files.infrastructure.repository import FileRepository
from melio.modules.files.ports import FileStorage


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckedUpload:
    name: str
    type: FileType
    content: bytes
    prepared: Prepared


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredUpload:
    upload: CheckedUpload
    location: str
    copy_location: str | None


def check_upload(name: str, content: bytes, *, rights_confirmed: bool) -> CheckedUpload:
    """Reading a file can take a while, so call it in a thread."""
    check_rights(rights_confirmed)
    check_size(len(content))
    file_type = detect_type(content, name)
    return CheckedUpload(
        name=tidy_name(name), type=file_type, content=content, prepared=prepare(file_type, content)
    )


async def store_upload(
    open_context: OpenContext, storage: FileStorage, upload: CheckedUpload
) -> StoredUpload:
    """The original is always kept, also when it cannot be read."""
    copy = upload.prepared.smaller_copy
    location = await storage.save(upload.content)
    try:
        copy_location = await storage.save(copy) if copy is not None else None
    except BaseException:
        await remove_unrecorded(open_context, storage, location)
        raise
    return StoredUpload(upload=upload, location=location, copy_location=copy_location)


async def discard_upload(
    open_context: OpenContext, storage: FileStorage, stored: StoredUpload
) -> None:
    """If it could not be recorded, nobody would ever find it."""
    locations = filter(None, (stored.location, stored.copy_location))
    await remove_unrecorded(open_context, storage, *locations)


async def add_file(
    ctx: Context, stored: StoredUpload, *, conversation_id: UUID, creator_id: UUID
) -> CreatorFile:
    """The caller checks whose conversation it is: this module knows nothing about them."""
    repository = FileRepository(ctx.session)
    others = await repository.attached_to(conversation_id, creator_id=creator_id)
    check_room(others)
    upload = stored.upload
    size = len(upload.content)
    prepared = whole_or_text(upload.prepared, size, others)
    now = ctx.clock.now()
    file = CreatorFile(
        id=ctx.ids.new_id(),
        creator_id=creator_id,
        conversation_id=conversation_id,
        name=upload.name,
        type=upload.type,
        size=size,
        location=stored.location,
        copy_location=stored.copy_location,
        read_as=prepared.read_as,
        problem=prepared.problem,
        text=prepared.text,
        text_is_cut=prepared.text_is_cut,
        rights_confirmed_at=now,
        created_at=now,
    )
    await repository.add(file)
    return file
