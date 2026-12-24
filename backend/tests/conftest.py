"""Shared test setup: a new database file for each test, built by the real migrations."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.context import Context
from melio.infra.database import Database
from melio.infra.settings import Settings
from melio.kernel.cities import City
from melio.kernel.clock import FixedClock
from melio.main import create_app, migrate
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.domain.creator import Creator, SocialAccount, SocialPlatform


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        llm_provider="fake",
        image_provider="fake",
    )


@pytest.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    # Alembic starts its own event loop, so it runs in another thread.
    await asyncio.to_thread(migrate, settings)
    app = create_app(settings)
    yield app
    await app.state.database.dispose()


@pytest.fixture
def database(app: FastAPI) -> Database:
    database: Database = app.state.database
    return database


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    # raise_app_exceptions=False: see the error response, as a real caller would.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def clock(app: FastAPI) -> FixedClock:
    app.state.clock = FixedClock(datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
    clock: FixedClock = app.state.clock
    return clock


@pytest.fixture
async def ctx(app: FastAPI, database: Database, clock: FixedClock) -> AsyncIterator[Context]:
    """For calling use cases directly. Do not mix it with `client`: it holds a transaction."""
    async with database.transaction() as session:
        yield Context.from_state(app.state, session)


@pytest.fixture
async def ana(ctx: Context) -> Creator:
    new = NewCreator(
        email="ana@example.com",
        social_account=SocialAccount(SocialPlatform.INSTAGRAM, "ana.eats"),
        name="Ana López",
        city=City.from_text("BCN"),
    )
    return await create_creator(ctx, new, hq_user="marta")
