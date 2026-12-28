"""Shapes of the HQ requests and responses."""

from datetime import date, datetime
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.schemas import RequestModel
from melio.kernel.cities import City
from melio.kernel.languages import Language
from melio.modules import ai, brands, partners
from melio.modules.analytics.api.exports import ExportLevel
from melio.modules.analytics.application.brands import HqBrand, HqBrandPage, OpenedBrand
from melio.modules.analytics.application.creators import HqCreator, HqCreatorPage

Cents = Annotated[int, Field(ge=0, le=brands.MAX_AMOUNT.amount_minor, examples=[1250])]


class BrandFiltersIn(RequestModel):
    city: str | None = Field(
        None, max_length=100, description="However it is written: BCN is Barcelona"
    )
    cuisine: brands.Cuisine | None = Field(None, description="Main or secondary")
    food_format: brands.FoodFormat | None = None
    equipment: list[brands.Equipment] = Field([], description="Brands that need any of these")
    average_price_from: Cents | None = Field(
        None, description="Average dish price in cents: 1250 is €12.50"
    )
    average_price_to: Cents | None = Field(None, description="In cents, included")
    desired_earnings_from: Cents | None = Field(
        None,
        description="Desired earnings per dish sold, in cents: 150 is €1.50. It looks at the "
        "amount for the menu and at those of single dishes.",
    )
    desired_earnings_to: Cents | None = Field(None, description="In cents, included")
    desired_earnings_answer: brands.EarningsAnswer | None = Field(
        None, description="`not_asked` if there is no answer yet, for the menu or for any dish"
    )
    complexity: brands.ComplexityLevel | None = None
    status: brands.BrandStatus | None = None
    created_from: date | None = Field(
        None, description="The day the conversation was opened, in UTC like all dates here"
    )
    created_to: date | None = Field(None, description="Included")

    def sent(self) -> dict[str, Any]:
        """Only the filters that were sent, for the record of exports."""
        names = set(BrandFiltersIn.model_fields)
        return self.model_dump(mode="json", include=names, exclude_defaults=True)

    def to_domain(self) -> brands.BrandFilters:
        return brands.BrandFilters(
            city=City.from_text(self.city) if self.city is not None else None,
            cuisine=self.cuisine,
            food_format=self.food_format,
            equipment=tuple(self.equipment),
            average_price=brands.Range(
                lowest=self.average_price_from, highest=self.average_price_to
            ),
            earnings=brands.Range(
                lowest=self.desired_earnings_from, highest=self.desired_earnings_to
            ),
            earnings_answer=self.desired_earnings_answer,
            complexity=self.complexity,
            status=self.status,
            created=brands.Range(lowest=self.created_from, highest=self.created_to),
        )


class BrandListIn(BrandFiltersIn):
    limit: int = Field(50, ge=1, le=100)
    before: UUID | None = Field(None, description="`next_before` of the previous page")


class BrandExportIn(BrandFiltersIn):
    level: ExportLevel = Field(
        ExportLevel.BRAND, description="One row per brand, or one row per dish"
    )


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


class HqCreatorWithBrandsOut(partners.HqCreatorOut):
    brands: int = Field(description="Including unfinished ones")
    confirmed_brands: int

    @classmethod
    def from_hq(cls, found: HqCreator) -> Self:
        return cls(
            **partners.HqCreatorOut.from_domain(found.creator).model_dump(),
            brands=found.brands.total,
            confirmed_brands=found.brands.confirmed,
        )


class HqCreatorPageOut(BaseModel):
    items: list[HqCreatorWithBrandsOut]
    next_before: UUID | None = Field(
        description="Send it as `before` to get the next page. Empty on the last page."
    )

    @classmethod
    def from_domain(cls, page: HqCreatorPage) -> Self:
        return cls(
            items=[HqCreatorWithBrandsOut.from_hq(found) for found in page.items],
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
