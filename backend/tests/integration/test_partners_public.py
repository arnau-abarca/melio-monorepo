"""What other modules can ask about a creator (task 1.23)."""

from dataclasses import asdict, fields, replace
from datetime import timedelta

from melio.infra.context import Context
from melio.kernel.cities import City
from melio.kernel.clock import FixedClock
from melio.modules import partners
from melio.modules.partners.application.profile import (
    accept_privacy_notice,
    correct_profile,
    get_profile,
)
from melio.modules.partners.domain.creator import (
    AudienceAnswer,
    Creator,
    FollowerRange,
)


async def test_the_ai_view_has_no_contact_details(ctx: Context, ana: Creator) -> None:
    await correct_profile(
        ctx,
        ana.id,
        {
            "follower_range": FollowerRange.UNDER_1K,
            "main_audience": AudienceAnswer(City.from_text("Valencia")),
        },
    )
    view = await partners.get_creator_for_ai(ctx, ana.id)
    assert asdict(view) == {
        "city": "Barcelona",
        "follower_range": "under_1k",
        "main_audience_city": "Valencia",
        "main_audience_not_sure": False,
    }
    for private in ("ana", "lópez", "example.com", str(ana.id)):
        assert private not in str(view).lower()


def test_the_ai_view_has_exactly_these_fields() -> None:
    """If this fails, check FR-4 before changing it: this data goes to an AI provider."""
    assert {f.name for f in fields(partners.CreatorForAi)} == {
        "city",
        "follower_range",
        "main_audience_city",
        "main_audience_not_sure",
    }


async def test_the_ai_view_before_and_after_not_sure(ctx: Context, ana: Creator) -> None:
    assert (await partners.get_creator_for_ai(ctx, ana.id)).main_audience_not_sure is False
    await correct_profile(ctx, ana.id, {"main_audience": AudienceAnswer(city=None)})
    view = await partners.get_creator_for_ai(ctx, ana.id)
    assert (view.main_audience_city, view.main_audience_not_sure) == (None, True)


async def test_has_accepted_current_privacy_notice(ctx: Context, ana: Creator) -> None:
    assert not await partners.has_accepted_current_privacy_notice(ctx, ana.id)
    await accept_privacy_notice(ctx, ana.id, version="v1")
    assert await partners.has_accepted_current_privacy_notice(ctx, ana.id)
    newer = ctx.settings.model_copy(update={"privacy_notice_version": "v2"})
    later = replace(ctx, settings=newer)
    assert not await partners.has_accepted_current_privacy_notice(later, ana.id)


async def test_last_activity_is_updated(ctx: Context, ana: Creator, clock: FixedClock) -> None:
    clock.advance(timedelta(days=30))
    await partners.record_creator_activity(ctx, ana.id)
    creator = await get_profile(ctx, ana.id)
    assert creator.last_activity_at == clock.now()
    assert creator.created_at == clock.now() - timedelta(days=30)
