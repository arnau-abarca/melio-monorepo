"""HQ requests that count (task 6.10)."""

from fastapi import APIRouter

from melio.infra.context import RequestContext
from melio.modules import brands
from melio.modules.analytics.api.schemas import ConceptSummaryOut

router = APIRouter(tags=["HQ: metrics"])


@router.get("/concepts/summary", summary="Count the concepts by cuisine and city, and by format")
async def concepts_summary(ctx: RequestContext) -> ConceptSummaryOut:
    """Every brand with a known cuisine or food format counts, including unfinished ones and
    those of internal testers."""
    return ConceptSummaryOut.from_domain(await brands.count_concepts(ctx))
