"""Creators are saved and read back unchanged (task 1.19)."""

from datetime import UTC, datetime
from uuid import uuid7

import pytest

from melio.infra.database import Database
from melio.kernel.cities import City
from melio.kernel.errors import ConflictError, NotFoundError
from melio.modules.partners.domain.creator import (
    AudienceAnswer,
    Creator,
    FollowerRange,
    SocialAccount,
    SocialPlatform,
)
from melio.modules.partners.infrastructure.repository import CreatorRepository

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)


def make(email: str) -> Creator:
    account = SocialAccount(SocialPlatform.INSTAGRAM, "ana")
    return Creator.create(id=uuid7(), email=email, social_account=account, now=NOW)


async def read(database: Database, creator: Creator) -> Creator:
    async with database.transaction() as session:
        return await CreatorRepository(session).get(creator.id)


async def test_save_and_read_a_creator(database: Database) -> None:
    creator = make("ana@example.com")
    async with database.transaction() as session:
        await CreatorRepository(session).add(creator)
    assert await read(database, creator) == creator  # nothing answered yet

    creator.correct(
        {
            "name": "Ana",
            "city": City.from_text("Barna"),
            "follower_range": FollowerRange.FROM_5K_TO_10K,
            "main_audience": AudienceAnswer(City.from_text("Badalona")),
        },
        NOW,
    )
    creator.accept_privacy_notice("v1", NOW)
    async with database.transaction() as session:
        await CreatorRepository(session).save(creator)
    assert await read(database, creator) == creator

    creator.correct({"main_audience": AudienceAnswer(city=None)}, NOW)
    async with database.transaction() as session:
        await CreatorRepository(session).save(creator)
    assert await read(database, creator) == creator  # "not sure" is not "not asked"


async def test_email_is_unique(database: Database) -> None:
    async with database.transaction() as session:
        await CreatorRepository(session).add(make("ana@example.com"))
    with pytest.raises(ConflictError) as error:
        async with database.transaction() as session:
            await CreatorRepository(session).add(make("ANA@example.com"))
    assert error.value.code == "email_taken"
    assert "ana@" not in str(error.value).lower()


async def test_unknown_creator(database: Database) -> None:
    with pytest.raises(NotFoundError):
        await read(database, make("ana@example.com"))
