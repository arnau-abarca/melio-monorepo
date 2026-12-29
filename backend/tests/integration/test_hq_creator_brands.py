"""HQ sees and exports every creator, with how many brands they have (task 6.7, FR-29)."""

import csv
import io
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from melio.kernel.clock import FixedClock
from melio.modules.analytics.application import creators as listing
from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.integration.test_studio_profile import PROFILE

CREATORS = "/v1/hq/creators"


async def export(client: httpx.AsyncClient) -> list[dict[str, str]]:
    """The rows as a spreadsheet reads them."""
    response = await client.get(f"{CREATORS}/export", headers=HQ)
    assert response.status_code == 200, response.text
    text = io.StringIO(response.content.decode("utf-8-sig"), newline="")
    return list(csv.DictReader(text, delimiter=";", strict=True))


async def never_started(client: httpx.AsyncClient, **more: Any) -> dict[str, Any]:
    """HQ created them, and they have done nothing else."""
    account = {"platform": "instagram", "handle": "@zoe"}
    body = {"email": "zoe@example.com", "social_account": account, **more}
    created: dict[str, Any] = (await client.post(CREATORS, headers=HQ, json=body)).json()
    return created


async def test_brands_and_confirmed_brands_of_every_creator(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    confirmed = await ready_to_confirm(app, client, ana)
    assert (await confirm(client, ana, confirmed["brand"]["id"])).status_code == 200
    await start(client, ana)
    await start(client, eva)
    zoe = await never_started(client)

    items = (await client.get(CREATORS, headers=HQ)).json()["items"]
    counts = [(c["email"], c["brands"], c["confirmed_brands"]) for c in items]
    assert counts == [
        ("zoe@example.com", 0, 0), ("eva@example.com", 1, 0), ("ana@example.com", 2, 1),
    ]  # fmt: skip
    assert items[0] == zoe | {"brands": 0, "confirmed_brands": 0}  # everything else is the same
    rows = await export(client)
    assert [(r["Email"], int(r["Brands"]), int(r["Confirmed brands"])) for r in rows] == counts


async def test_a_whole_row(app: FastAPI, client: httpx.AsyncClient, clock: FixedClock) -> None:
    ana = await new_creator(client, internal=True)
    answers = {
        "name": "=Ana", "city": "bcn", "follower_range": "1k_to_5k",
        "main_audience": {"city": "Madrid"},
    }  # fmt: skip
    assert (await client.patch(PROFILE, headers=ana, json=answers)).status_code == 200
    [row] = await export(client)
    now = f"{clock.now():%Y-%m-%d %H:%M:%S}"
    assert row == {
        "Creator ID": ana["X-Dev-Creator-Id"],
        "Email": "ana@example.com",
        "Name": "'=Ana",  # never a formula
        "Social platform": "tiktok",
        "Social account": "ana",
        "City": "Barcelona",
        "Market": "barcelona",
        "Follower range": "1k_to_5k",
        "Main audience city": "Madrid",
        "Brands": "0",
        "Confirmed brands": "0",
        "Internal tester": "yes",
        "Created (UTC)": now,
        "Last activity (UTC)": now,
        "Privacy notice accepted": app.state.settings.privacy_notice_version,
        "Privacy notice accepted on (UTC)": now,
    }


async def test_what_is_not_known_is_empty(client: httpx.AsyncClient) -> None:
    await never_started(client)
    [row] = await export(client)
    unknown = (
        "Name", "City", "Market", "Follower range", "Main audience city",
        "Privacy notice accepted", "Privacy notice accepted on (UTC)",
    )  # fmt: skip
    assert {row[column] for column in unknown} == {""}


async def test_not_sure_is_an_answer(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    await client.patch(PROFILE, headers=ana, json={"main_audience": {"not_sure": True}})
    [row] = await export(client)
    assert row["Main audience city"] == "not sure"


async def test_every_creator_and_not_only_a_page(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(5):
        await never_started(client, email=f"c{number}@example.com")
    whole_list = listing.list_creators
    pages = 0

    async def two_at_a_time(ctx: Any, *, limit: int, before: Any) -> Any:
        nonlocal pages
        pages += 1
        return await whole_list(ctx, limit=2, before=before)

    monkeypatch.setattr(listing, "list_creators", two_at_a_time)
    assert [row["Email"][:2] for row in await export(client)] == ["c4", "c3", "c2", "c1", "c0"]
    assert pages == 3


async def test_the_file(client: httpx.AsyncClient, clock: FixedClock) -> None:
    response = await client.get(f"{CREATORS}/export", headers=HQ)
    name = f"melio-creator-export-{clock.now():%Y-%m-%d}.csv"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    assert response.content.count(b"\r\n") == 1  # without creators, only the header


async def test_creators_cannot_export(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    assert (await client.get(f"{CREATORS}/export", headers=ana)).status_code == 401
