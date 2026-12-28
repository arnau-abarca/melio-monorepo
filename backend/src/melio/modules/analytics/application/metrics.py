"""The brand confirmation rate, where creators stop and what the AI costs (task 6.11, spec 9).

It is worked out from the recorded events, so it says when things happened and not only how the
brand is now.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Self
from uuid import UUID

from melio.infra.context import Context
from melio.infra.events import EventRecord, events_of_types
from melio.modules import ai

DAYS_TO_CONFIRM = 14
_TIME_TO_CONFIRM = timedelta(days=DAYS_TO_CONFIRM)


@dataclass(frozen=True, slots=True, kw_only=True)
class Journey:
    """How far a conversation got, and how much it cost."""

    started_at: datetime
    concept_identified: bool
    concept_accepted: bool
    confirmed_at: datetime | None
    ai_cost_micro_usd: int

    @property
    def confirmed_in_time(self) -> bool:
        if self.confirmed_at is None:
            return False
        return self.confirmed_at - self.started_at <= _TIME_TO_CONFIRM

    def is_recent(self, now: datetime) -> bool:
        """It still has time to be confirmed."""
        return now - self.started_at < _TIME_TO_CONFIRM


@dataclass(frozen=True, slots=True, kw_only=True)
class JourneyGroup:
    started: int
    concept_identified: int
    concept_accepted: int
    confirmed: int  # also after the 14 days
    confirmed_in_time: int
    ai_cost_micro_usd: int

    @classmethod
    def of(cls, journeys: Sequence[Journey]) -> Self:
        return cls(
            started=len(journeys),
            concept_identified=sum(one.concept_identified for one in journeys),
            concept_accepted=sum(one.concept_accepted for one in journeys),
            confirmed=sum(one.confirmed_at is not None for one in journeys),
            confirmed_in_time=sum(one.confirmed_in_time for one in journeys),
            ai_cost_micro_usd=sum(one.ai_cost_micro_usd for one in journeys),
        )

    @property
    def confirmation_percentage(self) -> float | None:
        return round(100 * self.confirmed_in_time / self.started, 1) if self.started else None

    @property
    def cost_per_conversation(self) -> int | None:
        return round(self.ai_cost_micro_usd / self.started) if self.started else None

    @property
    def cost_per_confirmed_brand(self) -> int | None:
        """What it costs to get one, so the conversations that stopped are paid for here too."""
        return round(self.ai_cost_micro_usd / self.confirmed) if self.confirmed else None


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmationMetrics:
    completed: JourneyGroup  # their 14 days are over: the metric
    recent: JourneyGroup  # they still have time


async def confirmation_metrics(ctx: Context) -> ConfirmationMetrics:
    """Without the conversations of internal testers, nor those where nobody wrote."""
    started = await events_of_types(ctx.session, "ConversationStarted")
    reached = await events_of_types(
        ctx.session, "ConceptIdentified", "ConceptAccepted", "BrandConfirmed"
    )
    first: dict[tuple[str, UUID], datetime] = {}  # when each brand first got there
    for event in reached:
        first.setdefault((event.type, event.record_id), event.occurred_at)
    costs = await ai.get_ai_costs_micro_usd(ctx)
    now = ctx.clock.now()
    journeys = [
        _journey(event, first, costs) for event in started if not event.details["is_internal_test"]
    ]
    return ConfirmationMetrics(
        completed=JourneyGroup.of([one for one in journeys if not one.is_recent(now)]),
        recent=JourneyGroup.of([one for one in journeys if one.is_recent(now)]),
    )


def _journey(
    started: EventRecord, first: Mapping[tuple[str, UUID], datetime], costs: Mapping[UUID, int]
) -> Journey:
    brand_id = UUID(started.details["brand_id"])
    return Journey(
        started_at=started.occurred_at,
        concept_identified=("ConceptIdentified", brand_id) in first,
        concept_accepted=("ConceptAccepted", brand_id) in first,
        confirmed_at=first.get(("BrandConfirmed", brand_id)),
        ai_cost_micro_usd=costs.get(started.record_id, 0),
    )
