"""Opening any creator's file (task 6.9, C11). For HQ only."""

from uuid import UUID

from melio.infra.context import Context
from melio.kernel.events import ActorType, DomainEvent
from melio.modules.files.domain.file import CreatorFile
from melio.modules.files.infrastructure.repository import FileRepository


async def take_file(ctx: Context, file_id: UUID, *, hq_user: str) -> CreatorFile:
    """It is recorded, so call it only to give the file to this person."""
    file = await FileRepository(ctx.session).get_for_hq(file_id)
    await ctx.publish(
        DomainEvent(
            type="FileDownloaded",
            record_type="file",
            record_id=file.id,
            creator_id=file.creator_id,
            actor_type=ActorType.HQ,
            actor_id=hq_user,
            occurred_at=ctx.clock.now(),
            # Not its name, which the creator wrote and may contain anything.
            details={"conversation_id": str(file.conversation_id), "file_type": file.type.value},
        )
    )
    return file
