"""HQ deletes a creator at their request (task 7.3, FR-33)."""

from uuid import uuid7

import httpx
from fastapi import FastAPI

from melio.infra.database import Database
from tests.integration.test_delete_creator import everything, with_data_everywhere
from tests.integration.test_hq_access import PAU, recorded
from tests.integration.test_hq_creators import body
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ
from tests.integration.test_studio_profile import PROFILE

CREATORS = "/v1/hq/creators"


async def test_hq_deletes_a_creator_and_it_is_recorded(
    app: FastAPI, client: httpx.AsyncClient, database: Database
) -> None:
    ana, conversation = await with_data_everywhere(app, client, "ana")
    url = f"{CREATORS}/{ana['X-Dev-Creator-Id']}"
    response = await client.delete(url, headers=PAU)
    assert response.status_code == 200
    proof = response.json()
    assert set(proof) == {"id", "deleted_at"}
    assert proof["id"] != ana["X-Dev-Creator-Id"]

    [event] = await recorded(database)  # that HQ opened the brand is not there any more
    assert (event.type, event.actor_id) == ("CreatorDeleted", "pau")
    assert (str(event.record_id), event.creator_id) == (proof["id"], None)

    # Nobody finds them, and they cannot go on as if nothing had happened.
    assert (await client.get(CREATORS, headers=HQ)).json()["items"] == []
    brand = await client.get(f"/v1/hq/brands/{conversation['brand']['id']}", headers=HQ)
    assert brand.status_code == 404
    assert (await client.get(PROFILE, headers=ana)).status_code == 404
    assert (await client.post(CONVERSATIONS, headers=ana)).status_code == 404
    again = await client.delete(url, headers=PAU)
    assert (again.status_code, again.json()["code"]) == (404, "creator_not_found")
    assert len(await recorded(database)) == 1

    # They can come back later, from nothing.
    back = await client.post(CREATORS, headers=HQ, json=body("ana@example.com"))
    assert back.status_code == 201


async def test_only_hq_can(app: FastAPI, client: httpx.AsyncClient, database: Database) -> None:
    ana, _ = await with_data_everywhere(app, client, "ana")
    before = await everything(database)
    url = f"{CREATORS}/{ana['X-Dev-Creator-Id']}"
    assert (await client.delete(url, headers=ana)).status_code == 401
    assert (await client.delete(url)).status_code == 401
    assert (await client.delete(f"{CREATORS}/{uuid7()}", headers=HQ)).status_code == 404
    assert (await client.delete(f"{CREATORS}/ana", headers=HQ)).status_code == 422
    assert await everything(database) == before
