"""Creators see and correct their own profile (task 1.21)."""

from typing import Any
from uuid import uuid7

import httpx
import pytest

HQ = {"X-Dev-HQ-User": "marta"}
PROFILE = "/v1/studio/profile"


async def new_creator(client: httpx.AsyncClient, email: str = "ana@example.com") -> dict[str, str]:
    """Creates a creator and returns the header to act as them."""
    body = {"email": email, "social_account": {"platform": "tiktok", "handle": "ana"}}
    created = (await client.post("/v1/hq/creators", headers=HQ, json=body)).json()
    return {"X-Dev-Creator-Id": created["id"]}


async def test_show_my_profile(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    profile = (await client.get(PROFILE, headers=ana)).json()
    assert profile["id"] == ana["X-Dev-Creator-Id"]
    assert profile["email"] == "ana@example.com"
    assert profile["privacy_notice"] == {
        "current_version": "v1",
        "accepted": False,
        "accepted_version": None,
        "accepted_at": None,
    }
    assert "is_internal_tester" not in profile


async def test_unknown_creator(client: httpx.AsyncClient) -> None:
    response = await client.get(PROFILE, headers={"X-Dev-Creator-Id": str(uuid7())})
    assert (response.status_code, response.json()["code"]) == (404, "creator_not_found")


async def test_correct_details_and_answer_questions(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    changes = {
        "name": "Ana",
        "city": "Hospitalet",
        "follower_range": "10k_to_50k",
        "main_audience": {"city": "Valencia"},
    }
    response = await client.patch(PROFILE, headers=ana, json=changes)
    assert response.status_code == 200
    profile = (await client.get(PROFILE, headers=ana)).json()
    assert profile == response.json()
    assert profile["name"] == "Ana"
    assert profile["city"]["standard"] == "L'Hospitalet de Llobregat"
    assert profile["follower_range"] == "10k_to_50k"
    assert profile["main_audience"]["city"]["standard"] == "Valencia"
    assert profile["email"] == "ana@example.com"  # not sent, so not changed

    await client.patch(PROFILE, headers=ana, json={"main_audience": {"not_sure": True}})
    await client.patch(PROFILE, headers=ana, json={"name": None})
    profile = (await client.get(PROFILE, headers=ana)).json()
    assert profile["main_audience"] == {"not_sure": True, "city": None}
    assert profile["name"] is None


async def test_only_my_own_profile_changes(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    eva = await new_creator(client, "eva@example.com")
    before = (await client.get(PROFILE, headers=eva)).json()
    await client.patch(PROFILE, headers=ana, json={"city": "Madrid"})
    assert (await client.get(PROFILE, headers=eva)).json() == before
    assert (await client.get(PROFILE, headers=ana)).json()["email"] == "ana@example.com"


async def test_cannot_point_at_another_profile(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    eva = await new_creator(client, "eva@example.com")
    response = await client.patch(
        PROFILE, headers=ana, json={"id": eva["X-Dev-Creator-Id"], "city": "Madrid"}
    )
    assert response.status_code == 422
    assert (await client.get(PROFILE, headers=eva)).json()["city"] is None


async def test_cannot_take_another_email(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    await new_creator(client, "eva@example.com")
    response = await client.patch(
        PROFILE, headers=ana, json={"city": "Madrid", "email": "eva@example.com"}
    )
    assert (response.status_code, response.json()["code"]) == (409, "email_taken")
    profile = (await client.get(PROFILE, headers=ana)).json()
    assert (profile["email"], profile["city"]) == ("ana@example.com", None)


@pytest.mark.parametrize(
    "wrong",
    [
        {"follower_range": "2k"},
        {"follower_range": None},
        {"email": None},
        {"email": "wrong"},
        {"main_audience": {}},
        {"main_audience": {"city": "Madrid", "not_sure": True}},
        {"is_internal_tester": True},
    ],
)
async def test_wrong_changes_are_rejected(client: httpx.AsyncClient, wrong: dict[str, Any]) -> None:
    ana = await new_creator(client)
    before = (await client.get(PROFILE, headers=ana)).json()
    assert (await client.patch(PROFILE, headers=ana, json=wrong)).status_code == 422
    assert (await client.get(PROFILE, headers=ana)).json() == before
