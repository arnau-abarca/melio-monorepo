"""HQ requests that count (tasks 6.10 and 6.11)."""

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.modules import brands
from melio.modules.analytics.api.schemas import ConceptSummaryOut, ConfirmationMetricsOut
from melio.modules.analytics.application import metrics

router = APIRouter(tags=["HQ: metrics"])


@router.get("/concepts/summary", summary="Count the concepts by cuisine and city, and by format")
async def concepts_summary(ctx: RequestContext) -> ConceptSummaryOut:
    """Every brand with a known cuisine or food format counts, including unfinished ones and
    those of internal testers."""
    return ConceptSummaryOut.from_domain(await brands.count_concepts(ctx))


@router.get(
    "/metrics/brand-confirmation-rate",
    summary="See how many conversations end in a confirmed brand",
)
async def brand_confirmation_rate(ctx: RequestContext) -> ConfirmationMetricsOut:
    """A conversation starts with the creator's first message. Those of internal testers are
    left out. Those of the last 14 days are shown apart, because they still have time."""
    return ConfirmationMetricsOut.from_domain(await metrics.confirmation_metrics(ctx))
