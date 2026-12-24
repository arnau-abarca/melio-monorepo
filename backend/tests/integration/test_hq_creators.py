"""HQ creates and lists creators (task 1.20)."""

from typing import Any

import httpx
import pytest
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.kernel.events import ActorType

HQ = {"X-Dev-HQ-User": "marta"}


def body(email: str = "ana@example.com", **extra: Any) -> dict[str, Any]:
    return {
        "email": email,
        "social_account": {"platform": "instagram", "handle": "@ana.eats"},
        **extra,
    }


async def test_create_a_creator(client: httpx.AsyncClient, database: Database) -> None:
    response = await client.post(
        "/v1/hq/creators", headers=HQ, json=body(name="Ana", city="BCN", is_internal_tester=True)
    )
    assert response.status_code == 201
    creator = response.json()
    assert creator["email"] == "ana@example.com"
    assert creator["social_account"] == {"platform": "instagram", "handle": "ana.eats"}
    assert creator["city"] == {"as_written": "BCN", "standard": "Barcelona", "market": "barcelona"}
    assert creator["is_internal_tester"] is True
    assert creator["main_audience"] is None

    async with database.transaction() as session:
        [event] = await session.scalars(select(EventRecord))
    assert event.type == "CreatorCreated"
    assert str(event.record_id) == str(event.creator_id) == creator["id"]
    assert (event.actor_type, event.actor_id) == (ActorType.HQ, "marta")
    assert "ana" not in str(event.details)


async def test_any_city_is_accepted_and_kept(client: httpx.AsyncClient) -> None:
    response = await client.post("/v1/hq/creators", headers=HQ, json=body(city="badalona"))
    assert response.json()["city"] == {
        "as_written": "badalona",
        "standard": "Badalona",
        "market": "other",
    }


async def test_repeated_email_is_rejected(client: httpx.AsyncClient, database: Database) -> None:
    await client.post("/v1/hq/creators", headers=HQ, json=body())
    response = await client.post("/v1/hq/creators", headers=HQ, json=body("ANA@example.com"))
    assert response.status_code == 409
    assert response.json() == {
        "code": "email_taken",
        "message": "Another creator already uses this email",
        "details": {"field": "email"},
    }
    async with database.transaction() as session:
        assert len(list(await session.scalars(select(EventRecord)))) == 1


@pytest.mark.parametrize(
    "wrong",
    [
        {"email": "ana"},
        {"social_account": {"platform": "myspace", "handle": "ana"}},
        {"social_account": {"platform": "tiktok", "handle": ""}},
        {"city": "..."},
        {"follower_range": "1k_to_5k"},  # only the creator answers this
    ],
)
async def test_wrong_details_are_rejected(client: httpx.AsyncClient, wrong: dict[str, Any]) -> None:
    response = await client.post("/v1/hq/creators", headers=HQ, json=body() | wrong)
    assert response.status_code == 422
    assert set(response.json()) == {"code", "message", "details"}


async def test_list_a_page_at_a_time(client: httpx.AsyncClient) -> None:
    for number in range(5):
        await client.post("/v1/hq/creators", headers=HQ, json=body(f"c{number}@example.com"))
    seen: list[str] = []
    params: dict[str, Any] = {"limit": 2}
    pages = 0
    while True:
        page = (await client.get("/v1/hq/creators", headers=HQ, params=params)).json()
        seen += [item["email"] for item in page["items"]]
        pages += 1
        if page["next_before"] is None:
            break
        params["before"] = page["next_before"]
    assert pages == 3
    assert seen == [f"c{number}@example.com" for number in (4, 3, 2, 1, 0)]


async def test_creators_cannot_use_hq_requests(client: httpx.AsyncClient) -> None:
    created = (await client.post("/v1/hq/creators", headers=HQ, json=body())).json()
    response = await client.get("/v1/hq/creators", headers={"X-Dev-Creator-Id": created["id"]})
    assert response.status_code == 401
