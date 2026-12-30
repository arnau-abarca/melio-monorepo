"""Shapes of the HQ requests and responses."""

from datetime import date, datetime
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, Field

from melio.infra.events import EventRecord
from melio.infra.schemas import RequestModel
from melio.kernel.cities import City
from melio.kernel.events import ActorType
from melio.kernel.languages import Language
from melio.modules import ai, brands, files, partners
from melio.modules.analytics.api.exports import ExportLevel
from melio.modules.analytics.application.brands import HqBrand, HqBrandPage, OpenedBrand
from melio.modules.analytics.application.creators import HqCreator, HqCreatorPage
from melio.modules.analytics.application.metrics import (
    DAYS_TO_CONFIRM,
    ConfirmationMetrics,
    JourneyGroup,
)

Cents = Annotated[int, Field(ge=0, le=brands.MAX_AMOUNT.amount_minor, examples=[1250])]

_FILES_URL = "/v1/hq/files"

PAGE_SIZE = "How many to show on each page"
PREVIOUS_PAGE = "`next_before` of the previous page. Leave it out for the first one."


class BrandFiltersIn(RequestModel):
    city: str | None = Field(
        None, max_length=100, description="However it is written: BCN is Barcelona"
    )
    cuisine: brands.Cuisine | None = Field(None, description="Main or secondary")
    food_format: brands.FoodFormat | None = Field(None, description="Such as burgers or bowls")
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
    complexity: brands.ComplexityLevel | None = Field(
        None, description="How hard it is for a kitchen, estimated by the assistant"
    )
    status: brands.BrandStatus | None = Field(
        None, description="`draft` until the creator confirms it"
    )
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
    limit: int = Field(50, ge=1, le=100, description=PAGE_SIZE)
    before: UUID | None = Field(None, description=PREVIOUS_PAGE)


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
    confirmed_brands: int = Field(description="Of those, how many are confirmed")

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


class HqFileOut(files.FileOut):
    download_link: str

    @classmethod
    def from_domain(cls, file: files.CreatorFile) -> Self:
        whole = files.FileOut.from_domain(file).model_dump()
        return cls(**whole, download_link=f"{_FILES_URL}/{file.id}")


class HqImageOut(ai.ImageOut):
    attempts: int = Field(description="How many times it was tried")
    cost_micro_usd: int = Field(description="Of all its attempts, in millionths of a dollar")
    created_at: datetime = Field(description="When it was asked for")

    @classmethod
    def from_hq(cls, image: ai.BrandImage) -> Self:
        return cls(
            **ai.ImageOut.from_domain(image, files_url=_FILES_URL).model_dump(),
            attempts=image.job.attempts,
            cost_micro_usd=image.job.cost_micro_usd,
            created_at=image.job.created_at,
        )


class HqEventOut(BaseModel):
    type: str = Field(examples=["ConceptAccepted"])
    occurred_at: datetime
    actor: ActorType = Field(description="Who did it")
    hq_user: str | None = Field(description="Only if it was HQ: who")
    record_type: str = Field(description="What it happened to", examples=["brand"])
    record_id: UUID = Field(description="The ID of that brand, conversation, file or image")
    details: dict[str, Any] = Field(description="Depends on the type. It can be empty.")

    @classmethod
    def from_record(cls, event: EventRecord) -> Self:
        return cls(
            type=event.type,
            occurred_at=event.occurred_at,
            actor=event.actor_type,
            hq_user=event.actor_id if event.actor_type is ActorType.HQ else None,
            record_type=event.record_type,
            record_id=event.record_id,
            details=event.details,
        )


class HqBrandDetailOut(HqBrandOut, brands.BrandDetailOut):
    """What the list shows, the whole brand as the creator sees it, and more."""

    original_words: list[str] = Field(
        description="What the creator said about the concept, in their own words, oldest first"
    )
    versions: list[brands.BrandVersionOut] = Field(
        description="Newest first: the first one is how the brand is now"
    )
    conversation: HqConversationOut
    files: list[HqFileOut] = Field(
        description="What the creator attached, oldest first. Also their chosen logo, if they "
        "attached it in another conversation."
    )
    images: list[HqImageOut] = Field(description="In the order in which they were asked for")
    events: list[HqEventOut] = Field(
        description="What has happened to the brand, its conversation, files and images, oldest "
        "first. Each time that HQ opened or downloaded something before is here too."
    )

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
            files=[HqFileOut.from_domain(file) for file in opened.files],
            images=[HqImageOut.from_hq(image) for image in opened.images],
            events=[HqEventOut.from_record(event) for event in opened.events],
        )


class CuisineAndCityOut(BaseModel):
    cuisines: list[brands.Cuisine] = Field(
        description="Two are a fusion, in any order: Greek-Mexican and Mexican-Greek count "
        "together. Empty if not known yet."
    )
    city: str | None = Field(description="Empty if not known yet")
    concepts: int


class FoodFormatCountOut(BaseModel):
    food_format: brands.FoodFormat | None = Field(description="Empty if not known yet")
    concepts: int


class ConceptSummaryOut(BaseModel):
    """Each concept is counted once in each list."""

    total: int = Field(description="Concepts with a known cuisine or food format")
    by_cuisine_and_city: list[CuisineAndCityOut] = Field(description="Most frequent first")
    by_food_format: list[FoodFormatCountOut] = Field(description="Most frequent first")

    @classmethod
    def from_domain(cls, counts: brands.ConceptCounts) -> Self:
        return cls(
            total=counts.total,
            by_cuisine_and_city=[
                CuisineAndCityOut(cuisines=list(cuisines), city=city, concepts=concepts)
                for (cuisines, city), concepts in counts.by_cuisine_and_city
            ],
            by_food_format=[
                FoodFormatCountOut(food_format=food_format, concepts=concepts)
                for food_format, concepts in counts.by_food_format
            ],
        )


class ConversationGroupOut(BaseModel):
    started: int = Field(description="Conversations")
    concept_identified: int = Field(description="Of those, how many got to a main cuisine")
    concept_accepted: int = Field(
        description="How many creators accepted the written concept. It is not required for "
        "confirming, so it can be lower than `confirmed`."
    )
    confirmed: int = Field(description="How many brands were confirmed, sooner or later")
    ai_cost_micro_usd: int = Field(
        description="Of all of them, in millionths of a dollar: 1000000 is $1"
    )
    ai_cost_per_conversation_micro_usd: int | None = Field(
        description="Empty without conversations"
    )
    ai_cost_per_confirmed_brand_micro_usd: int | None = Field(
        description="The cost of all the conversations, also the ones that stopped, divided by "
        "the confirmed brands. Empty without any."
    )

    @classmethod
    def from_domain(cls, group: JourneyGroup) -> Self:
        return cls(**cls._values(group))

    @staticmethod
    def _values(group: JourneyGroup) -> dict[str, Any]:
        return {
            "started": group.started,
            "concept_identified": group.concept_identified,
            "concept_accepted": group.concept_accepted,
            "confirmed": group.confirmed,
            "ai_cost_micro_usd": group.ai_cost_micro_usd,
            "ai_cost_per_conversation_micro_usd": group.cost_per_conversation,
            "ai_cost_per_confirmed_brand_micro_usd": group.cost_per_confirmed_brand,
        }


class CompletedConversationsOut(ConversationGroupOut):
    confirmed_in_time: int = Field(description="Within the 14 days: the ones that count")

    @classmethod
    def from_domain(cls, group: JourneyGroup) -> Self:
        return cls(**cls._values(group), confirmed_in_time=group.confirmed_in_time)


class ConfirmationMetricsOut(BaseModel):
    days_to_confirm: int = Field(description="How long a creator has to count as in time")
    confirmation_percentage: float | None = Field(
        description="The success metric: of the conversations whose 14 days are over, how many "
        "were confirmed in time. Empty if there are none yet.",
        examples=[12.5],
    )
    completed: CompletedConversationsOut = Field(description="Started 14 or more days ago")
    recent: ConversationGroupOut = Field(
        description="Started less than 14 days ago. They do not count for the percentage yet."
    )

    @classmethod
    def from_domain(cls, found: ConfirmationMetrics) -> Self:
        return cls(
            days_to_confirm=DAYS_TO_CONFIRM,
            confirmation_percentage=found.completed.confirmation_percentage,
            completed=CompletedConversationsOut.from_domain(found.completed),
            recent=ConversationGroupOut.from_domain(found.recent),
        )
