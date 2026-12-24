"""The application, its error format and the login stand-in (tasks 1.12 and 1.13)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from structlog.testing import capture_logs

from melio.infra.database import DbSession
from melio.infra.dev_login import CurrentCreatorId, CurrentHqUser
from melio.infra.events import EventRecord
from melio.infra.settings import Settings
from melio.kernel.errors import ConflictError, ValidationFailedError
from melio.kernel.events import ActorType
from melio.main import HOST, create_app, hq_section, studio_section


@pytest.fixture(autouse=True)
def sample_requests(app: FastAPI) -> None:
    studio, hq = studio_section(), hq_section()

    @studio.get("/sample")
    async def studio_sample(creator_id: CurrentCreatorId) -> dict[str, UUID]:
        return {"creator_id": creator_id}

    @studio.get("/incomplete")
    async def incomplete() -> None:
        raise ValidationFailedError("Not complete", details={"missing": ["logo"]})

    @studio.get("/crash")
    async def crash() -> None:
        raise RuntimeError("secret internal text")

    @studio.post("/save")
    async def save(session: DbSession, creator_id: CurrentCreatorId, fail: bool = False) -> None:
        session.add(
            EventRecord(
                type="Sample", record_type="sample", record_id=creator_id, creator_id=creator_id,
                actor_type=ActorType.CREATOR, occurred_at=datetime.now(UTC), details={},
            )
        )  # fmt: skip
        await session.flush()
        if fail:
            raise ConflictError("No")

    @hq.get("/sample")
    async def hq_sample(user: CurrentHqUser) -> dict[str, str]:
        return {"user": user}

    app.include_router(studio)
    app.include_router(hq)


CREATOR = {"X-Dev-Creator-Id": str(uuid7())}


async def test_health_and_docs(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/docs")).status_code == 200


def test_only_this_computer_can_connect() -> None:
    assert HOST == "127.0.0.1"


async def test_domain_error_format(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/studio/incomplete", headers=CREATOR)
    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_failed",
        "message": "Not complete",
        "details": {"missing": ["logo"]},
    }


async def test_unexpected_error_hides_the_cause(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/studio/crash", headers=CREATOR)
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert "secret" not in response.text
    assert "Traceback" not in response.text


async def test_unknown_address_and_wrong_method(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        missing = await client.get("/nothing-here")
    assert (missing.status_code, missing.json()["code"]) == (404, "not_found")
    # Logged as a plain number, not as "<HTTPStatus.NOT_FOUND: 404>"
    assert [type(e["status"]) for e in logs if e["event"] == "request"] == [int]
    wrong = await client.post("/health")
    assert (wrong.status_code, wrong.json()["code"]) == (405, "method_not_allowed")
    assert wrong.headers["allow"] == "GET"


async def test_invalid_request_names_the_field_but_not_the_value(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/v1/studio/save?fail=ana@example.com", headers=CREATOR)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_request"
    assert body["details"]["errors"][0]["field"] == "query.fail"
    assert "ana@example.com" not in response.text


async def test_a_failed_request_saves_nothing(app: FastAPI, client: httpx.AsyncClient) -> None:
    async def count() -> int | None:
        async with app.state.database.transaction() as session:
            total: int | None = await session.scalar(select(func.count(EventRecord.id)))
            return total

    failed = await client.post("/v1/studio/save?fail=true", headers=CREATOR)
    assert failed.status_code == 409
    assert await count() == 0
    assert (await client.post("/v1/studio/save", headers=CREATOR)).status_code == 200
    assert await count() == 1


@pytest.mark.parametrize("headers", [{}, {"X-Dev-Creator-Id": "ana"}, {"X-Dev-HQ-User": "ana"}])
async def test_creator_requests_need_a_creator(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get("/v1/studio/sample", headers=headers)
    assert (response.status_code, response.json()["code"]) == (401, "not_authenticated")


@pytest.mark.parametrize("headers", [{}, {"X-Dev-HQ-User": "  "}, CREATOR])
async def test_hq_requests_need_an_hq_user(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get("/v1/hq/sample", headers=headers)
    assert (response.status_code, response.json()["code"]) == (401, "not_authenticated")


async def test_the_right_header_is_accepted(client: httpx.AsyncClient) -> None:
    studio = await client.get("/v1/studio/sample", headers=CREATOR)
    assert studio.json() == {"creator_id": CREATOR["X-Dev-Creator-Id"]}
    hq = await client.get("/v1/hq/sample", headers={"X-Dev-HQ-User": "ana"})
    assert hq.json() == {"user": "ana"}


def test_refuses_to_start_in_production(settings: Settings) -> None:
    production = settings.model_copy(update={"environment": "production"})
    with pytest.raises(RuntimeError, match="login stand-in"):
        create_app(production)
