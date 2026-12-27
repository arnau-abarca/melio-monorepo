"""Shapes of the HQ responses."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.kernel.languages import Language
from melio.modules import ai, brands, partners
from melio.modules.analytics.application.brands import HqBrand, HqBrandPage, OpenedBrand


class HqBrandOut(brands.BrandOut):
    creator: partners.CreatorSummaryOut
    conversation_started_at: datetime | None = Field(
        description="When the creator sent their first message. Empty if they never wrote."
    )

    @classmethod
    def from_hq(cls, found: HqBrand) -> Self:
        return cls(
            **brands.BrandOut.from_domain(found.brand).model_dump(),
            creator=partners.CreatorSummaryOut.from_domain(found.creator),
            conversation_started_at=found.conversation.started_at,
        )


class HqBrandPageOut(BaseModel):
    items: list[HqBrandOut]
    next_before: UUID | None = Field(
        description="Send it as `before` to get the next page. Empty on the last page."
    )

    @classmethod
    def from_domain(cls, page: HqBrandPage) -> Self:
        return cls(
            items=[HqBrandOut.from_hq(found) for found in page.items],
            next_before=page.next_before,
        )


class HqConversationOut(BaseModel):
    id: UUID
    language: Language | None = Field(description="Empty until the concept is first saved")
    ai_cost_micro_usd: int = Field(
        description="What the AI has cost so far, in millionths of a dollar: 1000000 is $1"
    )
    messages: list[ai.MessageOut] = Field(description="What the creator reads, oldest first")


class HqBrandDetailOut(HqBrandOut, brands.BrandDetailOut):
    """What the list shows, the whole brand as the creator sees it, and more."""

    original_words: list[str] = Field(
        description="What the creator said about the concept, in their own words, oldest first"
    )
    versions: list[brands.BrandVersionOut] = Field(
        description="Newest first: the first one is how the brand is now"
    )
    conversation: HqConversationOut

    @classmethod
    def from_opened(cls, opened: OpenedBrand) -> Self:
        found = opened.found
        whole = brands.BrandDetailOut.from_view(opened.view).model_dump()
        return cls(
            **(whole | HqBrandOut.from_hq(found).model_dump()),
            original_words=list(found.brand.original_words),
            versions=[brands.BrandVersionOut.from_domain(v) for v in opened.versions],
            conversation=HqConversationOut(
                id=found.conversation.id,
                language=found.conversation.language,
                ai_cost_micro_usd=opened.ai_cost_micro_usd,
                messages=[ai.MessageOut.from_domain(message) for message in opened.messages],
            ),
        )
