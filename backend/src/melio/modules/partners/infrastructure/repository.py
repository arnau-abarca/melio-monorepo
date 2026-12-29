"""Saves and loads creators (task 1.19)."""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from melio.kernel.cities import City
from melio.kernel.errors import ConflictError, NotFoundError
from melio.modules.partners.domain.creator import (
    AudienceAnswer,
    Creator,
    FollowerRange,
    PrivacyAcceptance,
    SocialAccount,
    SocialPlatform,
)
from melio.modules.partners.infrastructure.tables import CreatorRecord


class CreatorRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, creator: Creator) -> None:
        record = CreatorRecord(id=creator.id, created_at=creator.created_at)
        _fill(record, creator)
        self._session.add(record)
        await self._flush()

    async def save(self, creator: Creator) -> None:
        _fill(await self._record(creator.id), creator)
        await self._flush()

    async def get(self, creator_id: UUID) -> Creator:
        return _to_creator(await self._record(creator_id))

    async def get_many(self, creator_ids: Iterable[UUID]) -> dict[UUID, Creator]:
        query = select(CreatorRecord).where(CreatorRecord.id.in_(set(creator_ids)))
        return {record.id: _to_creator(record) for record in await self._session.scalars(query)}

    async def list_newest_first(self, *, limit: int, before: UUID | None = None) -> list[Creator]:
        """IDs sort by creation time, so `before` continues after the last one seen."""
        query = select(CreatorRecord).order_by(CreatorRecord.id.desc()).limit(limit)
        if before is not None:
            query = query.where(CreatorRecord.id < before)
        return [_to_creator(record) for record in await self._session.scalars(query)]

    async def inactive_since(self, moment: datetime) -> list[UUID]:
        """Those who have done nothing after this moment."""
        query = select(CreatorRecord.id).where(CreatorRecord.last_activity_at <= moment)
        return list(await self._session.scalars(query.order_by(CreatorRecord.id)))

    async def delete(self, creator_id: UUID) -> None:
        await self._session.execute(delete(CreatorRecord).where(CreatorRecord.id == creator_id))

    async def _record(self, creator_id: UUID) -> CreatorRecord:
        record = await self._session.get(CreatorRecord, creator_id)
        if record is None:
            raise NotFoundError("This creator does not exist", code="creator_not_found")
        return record

    async def _flush(self) -> None:
        try:
            await self._session.flush()
        except IntegrityError as error:
            if "email" not in str(error.orig):
                raise
            raise ConflictError(
                "Another creator already uses this email",
                code="email_taken",
                details={"field": "email"},
            ) from None


def _fill(record: CreatorRecord, creator: Creator) -> None:
    audience = creator.main_audience
    audience_city = audience.city if audience else None
    record.email = creator.email
    record.social_platform = creator.social_account.platform.value
    record.social_handle = creator.social_account.handle
    record.name = creator.name
    record.city_as_written = creator.city.as_written if creator.city else None
    record.city = creator.city.standard if creator.city else None
    record.follower_range = creator.follower_range.value if creator.follower_range else None
    record.audience_not_sure = audience.not_sure if audience else None
    record.audience_city_as_written = audience_city.as_written if audience_city else None
    record.audience_city = audience_city.standard if audience_city else None
    record.privacy_notice_version = creator.privacy.version if creator.privacy else None
    record.privacy_accepted_at = creator.privacy.accepted_at if creator.privacy else None
    record.is_internal_tester = creator.is_internal_tester
    record.last_activity_at = creator.last_activity_at


def _city(as_written: str | None, standard: str | None) -> City | None:
    if as_written is None or standard is None:
        return None
    return City(as_written=as_written, standard=standard)


def _to_creator(record: CreatorRecord) -> Creator:
    audience = None
    if record.audience_not_sure is not None:
        audience = AudienceAnswer(_city(record.audience_city_as_written, record.audience_city))
    privacy = None
    if record.privacy_notice_version is not None and record.privacy_accepted_at is not None:
        privacy = PrivacyAcceptance(record.privacy_notice_version, record.privacy_accepted_at)
    return Creator(
        id=record.id,
        email=record.email,
        social_account=SocialAccount(SocialPlatform(record.social_platform), record.social_handle),
        name=record.name,
        city=_city(record.city_as_written, record.city),
        follower_range=FollowerRange(record.follower_range) if record.follower_range else None,
        main_audience=audience,
        privacy=privacy,
        is_internal_tester=record.is_internal_tester,
        created_at=record.created_at,
        last_activity_at=record.last_activity_at,
    )
