"""The Melio API (task 1.12). Start it with `uv run melio`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import APIRouter, Depends, FastAPI

from melio.infra.database import Database
from melio.infra.dev_login import current_creator_id, current_hq_user, refuse_outside_local
from melio.infra.errors import ErrorResponse, install_error_handlers
from melio.infra.events import EventBus
from melio.infra.logging import RequestLoggingMiddleware, configure_logging
from melio.infra.settings import BACKEND_DIR, Settings, get_settings
from melio.kernel.clock import SystemClock
from melio.kernel.ids import Uuid7IdGenerator
from melio.modules import brands
from melio.modules.partners.api import hq as partners_hq
from melio.modules.partners.api import studio as partners_studio

HOST = "127.0.0.1"  # this computer only, until real login exists
PORT = 8000

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "Not authenticated"},
    422: {"model": ErrorResponse, "description": "Not valid"},
}


def studio_section() -> APIRouter:
    """Requests for creators. Every one needs a creator."""
    return APIRouter(
        prefix="/v1/studio", dependencies=[Depends(current_creator_id)], responses=_ERRORS
    )


def hq_section() -> APIRouter:
    """Requests for the Melio team. Every one needs an HQ user."""
    return APIRouter(prefix="/v1/hq", dependencies=[Depends(current_hq_user)], responses=_ERRORS)


async def health() -> dict[str, str]:
    return {"status": "ok"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    refuse_outside_local(settings)
    configure_logging(settings.environment)
    database = Database(settings.resolved_database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await database.dispose()

    app = FastAPI(title="Melio API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.database = database
    app.state.events = EventBus()
    brands.register_subscribers(app.state.events)
    app.state.ids = Uuid7IdGenerator()
    app.state.clock = SystemClock()

    install_error_handlers(app)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_api_route("/health", health, tags=["health"])

    # Modules add their requests to these two sections.
    studio, hq = studio_section(), hq_section()
    studio.include_router(partners_studio.router)
    hq.include_router(partners_hq.router)
    app.include_router(studio)
    app.include_router(hq)
    return app


def migrate(settings: Settings) -> None:
    """Bring the database up to date. Safe to repeat."""
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = settings.resolved_database_url
    command.upgrade(config, "head")


def run() -> None:
    """The start command: update the local database, then serve on this computer only."""
    settings = get_settings()
    refuse_outside_local(settings)
    migrate(settings)
    # Our own middleware writes the line per request, so Uvicorn's is off.
    uvicorn.run(create_app(settings), host=HOST, port=PORT, access_log=False)
