"""The Melio API (task 1.12). Start it with `uv run melio`."""

import asyncio
import signal
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import APIRouter, Depends, FastAPI

from melio.api_docs import DESCRIPTION, TAGS, operation_id
from melio.infra.context import context_opener
from melio.infra.database import Database
from melio.infra.dev_login import current_creator_id, current_hq_user, refuse_outside_local
from melio.infra.errors import ErrorResponse, install_error_handlers
from melio.infra.events import EventBus
from melio.infra.logging import RequestLoggingMiddleware, configure_logging
from melio.infra.settings import BACKEND_DIR, Settings, get_settings
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.images.gemini import GeminiImageGenerator
from melio.integrations.llm.claude import AnthropicLlmProvider
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.integrations.storage.local import LocalFileStorage
from melio.kernel.clock import SystemClock
from melio.kernel.ids import Uuid7IdGenerator
from melio.modules import brands
from melio.modules.ai.agent import Agent
from melio.modules.ai.api import brands as ai_brands
from melio.modules.ai.api import studio as ai_studio
from melio.modules.ai.application import deletion as ai_deletion
from melio.modules.ai.application import images as ai_images
from melio.modules.ai.application.images import make_image
from melio.modules.ai.domain.images import ImageJob
from melio.modules.ai.domain.pricing import image_price_of, price_of
from melio.modules.ai.prompts import CURRENT_VERSION, load_instructions
from melio.modules.ai.turns import TurnRunner
from melio.modules.analytics.api import creators as analytics_creators
from melio.modules.analytics.api import hq as analytics_hq
from melio.modules.analytics.api import metrics as analytics_metrics
from melio.modules.brands.api import studio as brands_studio
from melio.modules.brands.application import deletion as brands_deletion
from melio.modules.files.api import hq as files_hq
from melio.modules.files.api import studio as files_studio
from melio.modules.files.application import deletion as files_deletion
from melio.modules.partners.api import hq as partners_hq
from melio.modules.partners.api import studio as partners_studio
from melio.modules.partners.application import deletion as partners_deletion
from melio.worker import Worker

HOST = "127.0.0.1"  # this computer only, until real login exists
PORT = 8000

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "`not_authenticated`"},
    422: {"model": ErrorResponse, "description": "`invalid_request`, or the code of one rule"},
}


def studio_section() -> APIRouter:
    """Requests for creators. Every one needs a creator."""
    return APIRouter(
        prefix="/v1/studio", dependencies=[Depends(current_creator_id)], responses=_ERRORS
    )


def hq_section() -> APIRouter:
    """Requests for the Melio team. Every one needs an HQ user."""
    return APIRouter(prefix="/v1/hq", dependencies=[Depends(current_hq_user)], responses=_ERRORS)


def create_llm(settings: Settings) -> AnthropicLlmProvider | FakeLlmProvider:
    if settings.llm_provider == "anthropic":
        price_of(settings.llm_model)  # fail now rather than after paying for a reply
        assert settings.anthropic_api_key is not None  # noqa: S101 - checked by Settings
        return AnthropicLlmProvider(
            api_key=settings.anthropic_api_key.get_secret_value(), model=settings.llm_model
        )
    return FakeLlmProvider(
        default=PreparedReply(
            text="This is a free test reply. The real assistant is off, so nothing is saved "
            "about your idea. The README explains how to turn it on."
        ),
        pause=0.1 if settings.environment == "local" else 0,
    )


def create_image_generator(settings: Settings) -> GeminiImageGenerator | FakeImageGenerator:
    if settings.image_provider == "gemini":
        image_price_of(settings.image_model)  # fail now rather than after paying for an image
        assert settings.gemini_api_key is not None  # noqa: S101 - checked by Settings
        return GeminiImageGenerator(
            api_key=settings.gemini_api_key.get_secret_value(), model=settings.image_model
        )
    return FakeImageGenerator(pause=3 if settings.environment == "local" else 0)


async def health() -> dict[str, str]:
    """Says that the service is on. It is the only request that anybody can make."""
    return {"status": "ok"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    refuse_outside_local(settings)
    configure_logging(settings.environment)
    database = Database(settings.resolved_database_url)
    llm = create_llm(settings)
    images = create_image_generator(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.worker_in_api:
            await app.state.worker.start()
        yield
        await close_app(app)

    app = FastAPI(
        title="Melio API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        generate_unique_id_function=operation_id,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.events = EventBus()
    app.state.ids = Uuid7IdGenerator()
    brands.register_subscribers(app.state.events)
    ai_images.register_subscribers(app.state.events, app.state.ids)
    # Every module with data of a creator has to be here, or some of it would stay (7.1).
    for deletion in (ai_deletion, brands_deletion, files_deletion):
        deletion.register_subscribers(app.state.events)
    app.state.clock = SystemClock()
    app.state.llm = llm
    app.state.images = images
    app.state.storage = LocalFileStorage(settings.data_dir / "files")
    instructions = load_instructions(settings.agent_instructions or CURRENT_VERSION)
    open_context = context_opener(app.state)

    async def make(job: ImageJob) -> None:
        await make_image(open_context, images, app.state.storage, job)

    async def remove_files() -> None:
        await files_deletion.remove_pending_files(open_context, app.state.storage)

    async def delete_inactive() -> None:
        await partners_deletion.delete_inactive_creators(open_context)

    app.state.worker = Worker(open_context, make, remove_files, delete_inactive)
    app.state.turns = TurnRunner(
        Agent(
            open_context=open_context,
            provider=llm,
            storage=app.state.storage,
            instructions=instructions,
        )
    )

    install_error_handlers(app)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_api_route("/health", health, summary="Check that the service is on", tags=["Health"])

    # Modules add their requests to these two sections.
    studio, hq = studio_section(), hq_section()
    studio.include_router(partners_studio.router)
    studio.include_router(ai_studio.router)
    studio.include_router(files_studio.router)
    studio.include_router(brands_studio.router)
    studio.include_router(ai_brands.router)
    hq.include_router(partners_hq.router)
    hq.include_router(analytics_creators.router)
    hq.include_router(analytics_hq.router)
    hq.include_router(files_hq.router)
    hq.include_router(analytics_metrics.router)
    app.include_router(studio)
    app.include_router(hq)
    return app


async def close_app(app: FastAPI) -> None:
    await asyncio.gather(app.state.turns.close(), app.state.worker.close())
    await app.state.llm.close()
    await app.state.images.close()
    await app.state.database.dispose()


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


async def work_until(settings: Settings, stop: asyncio.Event) -> None:
    """Only the worker, without serving any request."""
    app = create_app(settings)
    try:
        await app.state.worker.start()
        await stop.wait()
    finally:
        await close_app(app)


def run_worker() -> None:
    """The command for running the worker on its own, apart from the API."""
    settings = get_settings()
    refuse_outside_local(settings)
    if settings.worker_in_api:
        sys.exit("The API already runs the worker. Set MELIO_WORKER_IN_API=false first")
    migrate(settings)

    async def work() -> None:
        stop = asyncio.Event()
        for name in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(name, stop.set)
        await work_until(settings, stop)

    asyncio.run(work())
