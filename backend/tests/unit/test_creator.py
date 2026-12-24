"""Creator profile rules (task 1.18)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from melio.kernel.cities import City, Market
from melio.kernel.errors import ValidationFailedError
from melio.modules.partners.domain.creator import (
    AudienceAnswer,
    Creator,
    FollowerRange,
    SocialAccount,
    SocialPlatform,
)

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
LATER = NOW + timedelta(days=1)


def make(email: str = "ana@example.com", name: str | None = None) -> Creator:
    account = SocialAccount(SocialPlatform.INSTAGRAM, "ana.eats")
    return Creator.create(id=uuid7(), email=email, social_account=account, name=name, now=NOW)


def test_only_email_and_social_account_are_required() -> None:
    creator = make()
    assert creator.name is None
    assert creator.city is None
    assert creator.follower_range is None
    assert creator.main_audience is None
    assert creator.privacy is None
    assert creator.is_internal_tester is False
    assert creator.created_at == creator.last_activity_at == NOW


def test_email_and_name_are_tidied() -> None:
    creator = make(email=" Ana@Example.COM ", name="  Ana   López ")
    assert creator.email == "ana@example.com"
    assert creator.name == "Ana López"
    assert make(name="  ").name is None


@pytest.mark.parametrize(
    "email",
    [
        "",
        "ana",
        "ana@",
        "ana@example",
        "a b@example.com",
        "ana@example.com,",
        "<ana@example.com>",
        "mailto:ana@example.com",
        "ana..b@example.com",
        "ana@-example.com",
    ],
)
def test_wrong_email_is_rejected_without_repeating_it(email: str) -> None:
    with pytest.raises(ValidationFailedError) as error:
        make(email=email)
    assert error.value.code == "invalid_email"
    assert error.value.details == {"field": "email"}


def test_invisible_characters_are_removed_from_the_email() -> None:
    assert make(email="\ufeffana@example.com\u200b").email == "ana@example.com"


@pytest.mark.parametrize("email", ["ana.o'neil+melio@mail.example.co.uk", "núria@exàmple.cat"])
def test_unusual_but_real_emails_are_accepted(email: str) -> None:
    assert make(email=email).email == email


def test_the_at_sign_is_removed_from_the_account() -> None:
    assert SocialAccount(SocialPlatform.TIKTOK, " @ana ").handle == "ana"


@pytest.mark.parametrize("handle", ["", "@", "ana eats", "https://tiktok.com/@ana", "a@b.com"])
def test_wrong_account_is_rejected(handle: str) -> None:
    with pytest.raises(ValidationFailedError):
        SocialAccount(SocialPlatform.TIKTOK, handle)


def test_follower_ranges() -> None:
    assert len(FollowerRange) == 7
    with pytest.raises(ValueError, match="2k"):
        FollowerRange("2k")


def test_not_asked_not_sure_and_a_city_are_different_answers() -> None:
    creator = make()
    assert creator.main_audience is None
    creator.correct({"main_audience": AudienceAnswer(city=None)}, LATER)
    assert creator.main_audience is not None
    assert creator.main_audience.not_sure
    creator.correct({"main_audience": AudienceAnswer(City.from_text("Badalona"))}, LATER)
    assert not creator.main_audience.not_sure
    assert creator.main_audience.city is not None
    assert creator.main_audience.city.standard == "Badalona"
    assert creator.main_audience.city.market is Market.OTHER


def test_correcting_changes_only_what_is_given() -> None:
    creator = make(name="Ana")
    creator.correct({"city": City.from_text("BCN")}, LATER)
    assert (creator.name, creator.email) == ("Ana", "ana@example.com")
    assert creator.city == City("BCN", "Barcelona")
    assert creator.last_activity_at == LATER
    creator.correct({"name": None}, LATER)
    assert creator.name is None


def test_a_wrong_correction_changes_nothing() -> None:
    creator = make(name="Ana")
    with pytest.raises(ValidationFailedError):
        creator.correct({"name": "Eva", "email": "wrong"}, LATER)
    assert (creator.name, creator.last_activity_at) == ("Ana", NOW)


def test_accepting_the_privacy_notice() -> None:
    creator = make()
    assert not creator.has_accepted("v1")
    assert creator.accept_privacy_notice("v1", NOW) is True
    assert creator.accept_privacy_notice("v1", LATER) is False
    assert creator.privacy is not None
    assert creator.privacy.accepted_at == NOW  # the original date is kept
    assert creator.has_accepted("v1")
    assert not creator.has_accepted("v2")
    assert creator.accept_privacy_notice("v2", LATER) is True


def test_activity_never_goes_backwards() -> None:
    creator = make()
    creator.record_activity(LATER)
    creator.record_activity(NOW)
    assert creator.last_activity_at == LATER
