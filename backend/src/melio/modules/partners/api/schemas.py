"""Shapes of the requests and responses about creators."""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from melio.infra.schemas import CityOut, RequestModel
from melio.kernel.cities import City
from melio.modules.partners.domain.creator import (
    AudienceAnswer,
    Creator,
    FollowerRange,
    ProfileChanges,
    SocialAccount,
    SocialPlatform,
)

CityText = Annotated[str, Field(max_length=100, examples=["Barcelona"])]


class SocialAccountIn(RequestModel):
    platform: SocialPlatform
    handle: str = Field(examples=["@ana.eats"])

    def to_domain(self) -> SocialAccount:
        return SocialAccount(self.platform, self.handle)


class CreateCreatorIn(RequestModel):
    email: str = Field(examples=["ana@example.com"])
    social_account: SocialAccountIn
    name: str | None = None
    city: CityText | None = None
    is_internal_tester: bool = Field(
        default=False, description="Leaves this creator out of the success metric"
    )


class AudienceIn(RequestModel):
    """Where most of the audience is: either a city, or `not_sure: true`."""

    city: CityText | None = None
    not_sure: bool = Field(default=False, description="Only without a city")

    @model_validator(mode="after")
    def _one_answer(self) -> Self:
        if (self.city is None) != self.not_sure:
            raise ValueError("Give a city or not_sure, and not both")
        return self

    def to_domain(self) -> AudienceAnswer:
        return AudienceAnswer(City.from_text(self.city) if self.city is not None else None)


class ProfileChangesIn(RequestModel):
    """Send only what changes. `name` can be null to remove it."""

    # SkipJsonSchema: these can be left out but not sent as null, and the contract says so.
    email: str | SkipJsonSchema[None] = None
    social_account: SocialAccountIn | SkipJsonSchema[None] = None
    name: str | None = None
    city: CityText | SkipJsonSchema[None] = None
    follower_range: FollowerRange | SkipJsonSchema[None] = None
    main_audience: AudienceIn | SkipJsonSchema[None] = None

    @model_validator(mode="after")
    def _only_the_name_can_be_removed(self) -> Self:
        for field in sorted(self.model_fields_set - {"name"}):
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

    def to_domain(self) -> ProfileChanges:
        changes: ProfileChanges = {}
        if self.email is not None:
            changes["email"] = self.email
        if self.social_account is not None:
            changes["social_account"] = self.social_account.to_domain()
        if "name" in self.model_fields_set:
            changes["name"] = self.name
        if self.city is not None:
            changes["city"] = City.from_text(self.city)
        if self.follower_range is not None:
            changes["follower_range"] = self.follower_range
        if self.main_audience is not None:
            changes["main_audience"] = self.main_audience.to_domain()
        return changes


class PrivacyAcceptanceIn(RequestModel):
    version: str = Field(
        max_length=50, examples=["v1"], description="The version of the notice the creator saw"
    )


class SocialAccountOut(BaseModel):
    platform: SocialPlatform
    handle: str


class AudienceOut(BaseModel):
    not_sure: bool = Field(description="The creator answered that they do not know")
    city: CityOut | None = Field(description="Where most of the audience is")

    @classmethod
    def from_domain(cls, answer: AudienceAnswer) -> Self:
        city = CityOut.from_domain(answer.city) if answer.city else None
        return cls(not_sure=answer.not_sure, city=city)


class CreatorSummaryOut(BaseModel):
    """Who a brand belongs to, for HQ lists."""

    id: UUID
    email: str
    social_account: SocialAccountOut
    name: str | None
    is_internal_tester: bool

    @classmethod
    def from_domain(cls, creator: Creator) -> Self:
        account = creator.social_account
        return cls(
            id=creator.id,
            email=creator.email,
            social_account=SocialAccountOut(platform=account.platform, handle=account.handle),
            name=creator.name,
            is_internal_tester=creator.is_internal_tester,
        )


class HqCreatorOut(BaseModel):
    id: UUID
    email: str
    social_account: SocialAccountOut
    name: str | None
    city: CityOut | None
    follower_range: FollowerRange | None
    main_audience: AudienceOut | None = Field(description="Empty until the creator is asked")
    privacy_notice_version: str | None = Field(
        description="The last version they accepted. Empty if none yet."
    )
    privacy_accepted_at: datetime | None
    is_internal_tester: bool = Field(description="Left out of the success metric")
    created_at: datetime
    last_activity_at: datetime = Field(
        description="After 12 months without activity, everything about them is deleted"
    )

    @classmethod
    def from_domain(cls, creator: Creator) -> Self:
        account = creator.social_account
        audience = creator.main_audience
        return cls(
            id=creator.id,
            email=creator.email,
            social_account=SocialAccountOut(platform=account.platform, handle=account.handle),
            name=creator.name,
            city=CityOut.from_domain(creator.city) if creator.city else None,
            follower_range=creator.follower_range,
            main_audience=AudienceOut.from_domain(audience) if audience else None,
            privacy_notice_version=creator.privacy.version if creator.privacy else None,
            privacy_accepted_at=creator.privacy.accepted_at if creator.privacy else None,
            is_internal_tester=creator.is_internal_tester,
            created_at=creator.created_at,
            last_activity_at=creator.last_activity_at,
        )


class DeletionOut(BaseModel):
    id: UUID = Field(description="Of this deletion. It is new, and says nothing about the creator")
    deleted_at: datetime


class PrivacyNoticeOut(BaseModel):
    current_version: str = Field(description="The one to show and accept")
    accepted: bool = Field(description="Whether the creator accepted the current version")
    accepted_version: str | None = Field(
        description="The last one they accepted, which can be an older one"
    )
    accepted_at: datetime | None = Field(description="When they accepted that one")


class ProfileOut(BaseModel):
    id: UUID
    email: str
    social_account: SocialAccountOut
    name: str | None
    city: CityOut | None
    follower_range: FollowerRange | None
    main_audience: AudienceOut | None = Field(description="Empty until the creator answers")
    privacy_notice: PrivacyNoticeOut

    @classmethod
    def from_domain(cls, creator: Creator, *, current_notice: str) -> Self:
        account = creator.social_account
        audience = creator.main_audience
        return cls(
            id=creator.id,
            email=creator.email,
            social_account=SocialAccountOut(platform=account.platform, handle=account.handle),
            name=creator.name,
            city=CityOut.from_domain(creator.city) if creator.city else None,
            follower_range=creator.follower_range,
            main_audience=AudienceOut.from_domain(audience) if audience else None,
            privacy_notice=PrivacyNoticeOut(
                current_version=current_notice,
                accepted=creator.has_accepted(current_notice),
                accepted_version=creator.privacy.version if creator.privacy else None,
                accepted_at=creator.privacy.accepted_at if creator.privacy else None,
            ),
        )
