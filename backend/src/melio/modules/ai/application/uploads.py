"""Attaching a file to a conversation (task 4.5). The agent sees it with the next message."""

import asyncio
from uuid import UUID

from melio.infra.context import OpenContext
from melio.modules import files, partners
from melio.modules.ai.infrastructure.repository import ConversationRepository


async def attach_file(
    open_context: OpenContext,
    storage: files.FileStorage,
    conversation_id: UUID,
    *,
    name: str,
    content: bytes,
    rights_confirmed: bool,
    creator_id: UUID,
) -> files.CreatorFile:
    """No transaction is open while the file is read and stored, because it can take a while."""
    async with open_context() as ctx:
        await ConversationRepository(ctx.session).get(conversation_id, creator_id=creator_id)
    checked = await asyncio.to_thread(
        files.check_upload, name, content, rights_confirmed=rights_confirmed
    )
    stored = await files.store_upload(open_context, storage, checked)
    try:
        async with open_context() as ctx:
            file = await files.add_file(
                ctx, stored, conversation_id=conversation_id, creator_id=creator_id
            )
            await partners.record_creator_activity(ctx, creator_id)
    except BaseException:
        await files.discard_upload(open_context, storage, stored)
        raise
    return file
