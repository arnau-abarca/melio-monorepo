"""The creator profile (task 1.18, FR-1 to FR-3)."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Self, TypedDict
from uuid import UUID

from melio.kernel.cities import City
from melio.kernel.errors import ValidationFailedError

# Letters of any language, so that "núria@exàmple.cat" is accepted.
_EMAIL = re.compile(
    r"[\w!#$%&'*+/=?^`{|}~-]+(\.[\w!#$%&'*+/=?^`{|}~-]+)*"  # name
    r"@([^\W_]([^\W_]|-)*(?<!-)\.)+[^\W\d_]{2,}"  # domain
)


class SocialPlatform(StrEnum):
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"
    X = "x"
    TWITCH = "twitch"
    FACEBOOK = "facebook"
    OTHER = "other"


class FollowerRange(StrEnum):
    """The seven ranges in section 13.2 of the solution design."""

    UNDER_1K = "under_1k"
    FROM_1K_TO_5K = "1k_to_5k"
    FROM_5K_TO_10K = "5k_to_10k"
    FROM_10K_TO_50K = "10k_to_50k"
    FROM_50K_TO_100K = "50k_to_100k"
    FROM_100K_TO_500K = "100k_to_500k"
    OVER_500K = "over_500k"


def _invalid(field: str, message: str) -> ValidationFailedError:
    # Names the field but never repeats the value, which may be personal data.
    return ValidationFailedError(message, code=f"invalid_{field}", details={"field": field})


@dataclass(frozen=True, slots=True)
class SocialAccount:
    platform: SocialPlatform
    handle: str  # without the @

    def __post_init__(self) -> None:
        handle = self.handle.strip().removeprefix("@")
        if not handle or len(handle) > 100 or re.search(r"[\s/@]", handle):
            raise _invalid("social_account", "Give the account name only, such as @melio")
        object.__setattr__(self, "handle", handle)


@dataclass(frozen=True, slots=True)
class AudienceAnswer:
    """Where most of the audience is: a city, or "not sure" (no city).

    A creator who has not been asked yet has no `AudienceAnswer` at all.
    """

    city: City | None

    @property
    def not_sure(self) -> bool:
        return self.city is None


@dataclass(frozen=True, slots=True)
class PrivacyAcceptance:
    version: str
    accepted_at: datetime


class ProfileChanges(TypedDict, total=False):
    """Only the details being corrected. Only the name can be removed."""

    email: str
    social_account: SocialAccount
    name: str | None
    city: City
    follower_range: FollowerRange
    main_audience: AudienceAnswer


def _clean_email(email: str) -> str:
    # Invisible characters and capitals would let one person be registered twice.
    email = "".join(c for c in email if unicodedata.category(c) != "Cf").strip().lower()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        raise _invalid("email", "A valid email is required")
    return email


def _clean_name(name: str | None) -> str | None:
    name = " ".join((name or "").split())
    if len(name) > 100:
        raise _invalid("name", "The name is too long")
    return name or None


@dataclass(slots=True, kw_only=True)
class Creator:
    id: UUID
    email: str
    social_account: SocialAccount
    name: str | None = None
    city: City | None = None
    follower_range: FollowerRange | None = None
    main_audience: AudienceAnswer | None = None
    privacy: PrivacyAcceptance | None = None
    is_internal_tester: bool = False
    created_at: datetime
    last_activity_at: datetime

    @classmethod
    def create(
        cls,
        *,
        id: UUID,
        email: str,
        social_account: SocialAccount,
        name: str | None = None,
        city: City | None = None,
        is_internal_tester: bool = False,
        now: datetime,
    ) -> Self:
        return cls(
            id=id,
            email=_clean_email(email),
            social_account=social_account,
            name=_clean_name(name),
            city=city,
            is_internal_tester=is_internal_tester,
            created_at=now,
            last_activity_at=now,
        )

    def correct(self, changes: ProfileChanges, now: datetime) -> None:
        # Everything is checked before anything changes.
        email = _clean_email(changes["email"]) if "email" in changes else self.email
        name = _clean_name(changes["name"]) if "name" in changes else self.name
        self.email = email
        self.name = name
        self.social_account = changes.get("social_account", self.social_account)
        self.city = changes.get("city", self.city)
        self.follower_range = changes.get("follower_range", self.follower_range)
        self.main_audience = changes.get("main_audience", self.main_audience)
        self.record_activity(now)

    def has_accepted(self, version: str) -> bool:
        return self.privacy is not None and self.privacy.version == version

    def accept_privacy_notice(self, version: str, now: datetime) -> bool:
        """Returns whether this is new. Repeating it keeps the original date."""
        self.record_activity(now)
        if self.has_accepted(version):
            return False
        self.privacy = PrivacyAcceptance(version=version, accepted_at=now)
        return True

    def record_activity(self, now: datetime) -> None:
        self.last_activity_at = max(self.last_activity_at, now)
