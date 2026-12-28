"""Reading every creator's conversations (tasks 2.21 and 6.11). For HQ only."""

from collections import Counter
from collections.abc import Iterable
from uuid import UUID

from melio.infra.context import Context
from melio.modules.ai.application.conversations import VisibleMessage, visible_messages
from melio.modules.ai.domain.conversation import Conversation
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.infrastructure.repository import ConversationRepository


async def get_conversations_of_brands(
    ctx: Context, brand_ids: Iterable[UUID]
) -> dict[UUID, Conversation]:
    """By brand. Every brand has one, because they are created together (FR-7)."""
    return await ConversationRepository(ctx.session).of_brands(brand_ids)


async def get_visible_messages(ctx: Context, conversation_id: UUID) -> list[VisibleMessage]:
    """What the creator reads, oldest first."""
    return visible_messages(await ConversationRepository(ctx.session).messages(conversation_id))


async def get_ai_cost_micro_usd(ctx: Context, conversation_id: UUID) -> int:
    """What all the runs and images of a conversation cost, failed ones included, in millionths
    of a dollar."""
    runs = await ConversationRepository(ctx.session).total_cost_micro_usd(conversation_id)
    return runs + await ImageJobRepository(ctx.session).total_cost_micro_usd(conversation_id)


async def get_ai_costs_micro_usd(ctx: Context) -> dict[UUID, int]:
    """The same, of all the conversations at once. Without the ones that cost nothing yet."""
    runs = Counter(await ConversationRepository(ctx.session).costs_micro_usd())
    runs.update(await ImageJobRepository(ctx.session).costs_micro_usd())
    return dict(runs)
