"""One readable log line per request (task 1.5)."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from structlog.testing import capture_logs

from melio.infra.logging import RequestLoggingMiddleware, configure_logging


def make_app() -> FastAPI:
    app = FastAPI()

    @app.get("/hello")
    async def hello() -> dict[str, str]:
        return {"hello": "world"}

    @app.get("/stream")
    async def stream() -> StreamingResponse:
        async def chunks() -> AsyncIterator[str]:
            for word in ("one ", "two ", "three"):
                yield word

        return StreamingResponse(chunks(), media_type="text/event-stream")

    app.add_middleware(RequestLoggingMiddleware)
    return app


@pytest.fixture
def client() -> httpx.AsyncClient:
    configure_logging("test")
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=make_app()), base_url="http://t")


async def test_one_line_per_request_with_all_fields(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        response = await client.get("/hello")
    requests = [entry for entry in logs if entry["event"] == "request"]
    assert len(requests) == 1
    line = requests[0]
    assert line["method"] == "GET"
    assert line["path"] == "/hello"
    assert line["status"] == 200
    assert line["duration_ms"] >= 0
    assert response.headers["x-request-id"]


async def test_unknown_address_is_logged_too(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        await client.get("/does-not-exist")
    assert [entry["status"] for entry in logs if entry["event"] == "request"] == [404]


async def test_request_id_from_caller_is_reused(client: httpx.AsyncClient) -> None:
    response = await client.get("/hello", headers={"X-Request-ID": "abc123"})
    assert response.headers["x-request-id"] == "abc123"


async def test_streamed_response_is_delivered_and_logged(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        response = await client.get("/stream")
    assert response.text == "one two three"
    assert [entry["status"] for entry in logs if entry["event"] == "request"] == [200]
