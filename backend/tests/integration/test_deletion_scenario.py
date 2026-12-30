"""Acceptance scenario 10 of the spec: a creator asks for deletion, and their data no longer appears
in HQ or its exports (task 7.6). What is left in the database is in `test_delete_creator.py`.
"""

import httpx
from fastapi import FastAPI

from melio.kernel.clock import FixedClock
from tests.integration.test_confirm_brand import confirm
from tests.integration.test_confirmation_scenarios import (
    creator_from,
    from_idea_to_concept,
    the_rest,
)
from tests.integration.test_hq_concepts import SUMMARY
from tests.integration.test_hq_metrics import RATE
from tests.integration.test_studio_brands import get
from tests.integration.test_studio_conversations import HQ

BRANDS, CREATORS = "/v1/hq/brands", "/v1/hq/creators"
# Everything that HQ can ask for about all the creators, and something of Ana's in each answer.
PAGES = {
    CREATORS: "ana@example.com",
    f"{CREATORS}/export": "ana@example.com",
    BRANDS: "ana@example.com",
    f"{BRANDS}/export": "ana@example.com",
    f"{BRANDS}/export?level=dish": "ana@example.com",
    SUMMARY: "Barcelona",
    RATE: '"started":2',
}


async def seen_by_hq(client: httpx.AsyncClient) -> dict[str, str]:
    seen = {}
    for page in PAGES:
        response = await client.get(page, headers=HQ)
        assert response.status_code == 200
        seen[page] = response.text
    return seen


async def test_scenario_10_a_creator_asks_for_deletion(
    app: FastAPI, client: httpx.AsyncClient, clock: FixedClock
) -> None:
    eva = await creator_from(client, "eva", "Madrid")
    await from_idea_to_concept(app, client, eva)
    only_eva = await seen_by_hq(client)

    ana = await creator_from(client, "ana", "Barcelona")
    conversation = await from_idea_to_concept(app, client, ana)
    brand_id = conversation["brand"]["id"]
    await the_rest(app, client, ana, conversation)
    assert (await confirm(client, ana, brand_id)).status_code == 200
    logo = f"/v1/hq/files/{(await get(client, ana, brand_id))['logo_file_id']}"
    with_ana = await seen_by_hq(client)
    for page, hers in PAGES.items():
        assert hers in with_ana[page], page
        assert hers not in only_eva[page], page
    for link in (f"{BRANDS}/{brand_id}", logo):
        assert (await client.get(link, headers=HQ)).status_code == 200

    deleted = await client.delete(f"{CREATORS}/{ana['X-Dev-Creator-Id']}", headers=HQ)
    assert deleted.status_code == 200
    # As if she had never been there, and nothing of Eva's has changed.
    assert await seen_by_hq(client) == only_eva
    for link in (f"{BRANDS}/{brand_id}", logo):
        assert (await client.get(link, headers=HQ)).status_code == 404


def test_no_page_of_hq_is_left_out(app: FastAPI) -> None:
    """If this fails, there is a new HQ request: add it above."""
    pages = {
        path
        for path, methods in app.openapi()["paths"].items()
        if path.startswith("/v1/hq") and "get" in methods and "{" not in path
    }
    assert pages == {page.split("?")[0] for page in PAGES}
