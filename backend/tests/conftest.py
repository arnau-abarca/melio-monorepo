"""Shared test setup: a new database file for each test, built by the real migrations."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.infra.settings import Settings
from melio.main import create_app, migrate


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
