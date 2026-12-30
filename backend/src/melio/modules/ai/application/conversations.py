"""Starting, listing and reopening conversations (task 2.13)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from melio.infra.context import Context
from melio.kernel.errors import ForbiddenError
from melio.modules import brands, partners
from melio.modules.ai.domain.conversation import (
    Conversation,
    StoredMessage,
    is_unanswered,
)
from melio.modules.ai.infrastructure.repository import ConversationRepository
from melio.modules.ai.ports import AgentReply, CreatorMessage


@dataclass(frozen=True, slots=True)
class ConversationWithBrand:
    conversation: Conversation
    brand: brands.Brand


@dataclass(frozen=True, slots=True, kw_only=True)
class VisibleMessage:
    """What a person reads. Our notes, the actions and private thinking stay out."""

    from_creator: bool
    text: str
    created_at: datetime


async def start_conversation(ctx: Context, creator_id: UUID) -> ConversationWithBrand:
    """Each conversation gets its own empty brand (FR-7)."""
    if not await partners.has_accepted_current_privacy_notice(ctx, creator_id):
        raise ForbiddenError(
            "Accept the current privacy notice before starting a conversation",
            code="privacy_notice_not_accepted",
            details={"current_version": ctx.settings.privacy_notice_version},
        )
    brand = await brands.create_empty_brand(ctx, creator_id)
    conversation = Conversation(
        id=ctx.ids.new_id(),
        creator_id=creator_id,
        brand_id=brand.id,
        is_internal_test=await partners.is_internal_tester(ctx, creator_id),
        created_at=ctx.clock.now(),
    )
    await ConversationRepository(ctx.session).add(conversation)
    await partners.record_creator_activity(ctx, creator_id)
    return ConversationWithBrand(conversation, brand)


async def list_conversations(ctx: Context, creator_id: UUID) -> list[ConversationWithBrand]:
    """Newest first."""
    found = {brand.id: brand for brand in await brands.list_brands(ctx, creator_id=creator_id)}
    conversations = await ConversationRepository(ctx.session).list_for_creator(creator_id)
    return [ConversationWithBrand(c, found[c.brand_id]) for c in conversations]


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenedConversation:
    found: ConversationWithBrand
    messages: list[VisibleMessage]
    is_unanswered: bool


async def open_conversation(
    ctx: Context, conversation_id: UUID, *, creator_id: UUID
) -> OpenedConversation:
    repository = ConversationRepository(ctx.session)
    conversation = await repository.get(conversation_id, creator_id=creator_id)
    brand = await brands.get_brand(ctx, conversation.brand_id, creator_id=creator_id)
    messages = await repository.messages(conversation_id)
    return OpenedConversation(
        found=ConversationWithBrand(conversation, brand),
        messages=visible_messages(messages),
        is_unanswered=is_unanswered(messages),
    )


def visible_messages(messages: list[StoredMessage]) -> list[VisibleMessage]:
    visible = []
    for message in messages:
        if isinstance(message.item, CreatorMessage | AgentReply) and message.item.text.strip():
            visible.append(
                VisibleMessage(
                    from_creator=isinstance(message.item, CreatorMessage),
                    text=message.item.text,
                    created_at=message.created_at,
                )
            )
    return visible
