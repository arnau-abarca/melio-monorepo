"""Shared test setup: a new database file for each test, built by the real migrations.

The migrations run once per test run, and each test gets its own copy of the empty result.
"""

import asyncio
import shutil
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

from melio.infra.context import Context
from melio.infra.database import Database
from melio.infra.settings import Settings
from melio.integrations.llm.fake import FakeLlmProvider
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.cities import City
from melio.kernel.clock import FixedClock
from melio.main import create_app, migrate
from melio.modules.ai import TextPiece, TurnRequest, TurnResult
from melio.modules.partners.application.creators import NewCreator, create_creator
from melio.modules.partners.domain.creator import Creator, SocialAccount, SocialPlatform


def settings_in(folder: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        data_dir=folder,
        database_url=f"sqlite+aiosqlite:///{folder / 'test.db'}",
        llm_provider="fake",
        image_provider="fake",
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return settings_in(tmp_path)


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    """The temporary-folder version of the file storage: the same one as the app in a test."""
    return LocalFileStorage(tmp_path / "files")


@pytest.fixture(scope="session")
def empty_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("empty")
    migrate(settings_in(folder))
    return folder / "test.db"


@pytest.fixture
async def app(settings: Settings, tmp_path: Path, empty_database: Path) -> AsyncIterator[FastAPI]:
    shutil.copy(empty_database, tmp_path / "test.db")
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


@pytest.fixture
def gate(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    """The assistant stops after its first word until the gate opens."""
    gate = asyncio.Event()
    play = FakeLlmProvider.stream_turn

    async def stream_turn(
        self: FakeLlmProvider, request: TurnRequest
    ) -> AsyncIterator[TextPiece | TurnResult]:
        async for item in play(self, request):
            yield item
            await gate.wait()

    monkeypatch.setattr(FakeLlmProvider, "stream_turn", stream_turn)
    return gate


@pytest.fixture
async def live(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error", lifespan="off"))
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:  # noqa: ASYNC110 - Uvicorn has no event for this
            await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
        yield client
    server.should_exit = True
    await serving
