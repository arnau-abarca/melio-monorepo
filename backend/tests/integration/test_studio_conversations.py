"""Creators start, list and reopen their conversations (task 2.13)."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import httpx
from fastapi import FastAPI

from melio.infra.context import Context
from melio.infra.database import Database
from melio.modules.ai import (
    ActionResult,
    ActionResults,
    AgentReply,
    CreatorMessage,
    SystemNote,
)
from melio.modules.ai.infrastructure.repository import ConversationRepository

HQ = {"X-Dev-HQ-User": "marta"}
CONVERSATIONS = "/v1/studio/conversations"


async def new_creator(
    client: httpx.AsyncClient, name: str = "ana", *, accept: bool = True, internal: bool = False
) -> dict[str, str]:
    """Creates a creator and returns the header to act as them."""
    body = {
        "email": f"{name}@example.com",
        "social_account": {"platform": "tiktok", "handle": name},
        "city": "Vic",
        "is_internal_tester": internal,
    }
    created = (await client.post("/v1/hq/creators", headers=HQ, json=body)).json()
    headers = {"X-Dev-Creator-Id": created["id"]}
    if accept:
        url = "/v1/studio/profile/privacy-acceptance"
        assert (await client.post(url, headers=headers, json={"version": "v1"})).is_success
    return headers


async def test_needs_the_privacy_notice(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client, accept=False)
    response = await client.post(CONVERSATIONS, headers=ana)
    assert response.status_code == 403
    assert response.json()["code"] == "privacy_notice_not_accepted"
    assert response.json()["details"] == {"current_version": "v1"}
    assert (await client.get(CONVERSATIONS, headers=ana)).json() == {"items": []}


async def test_an_old_acceptance_is_not_enough(client: httpx.AsyncClient, app: FastAPI) -> None:
    ana = await new_creator(client)
    app.state.settings = app.state.settings.model_copy(update={"privacy_notice_version": "v2"})
    assert (await client.post(CONVERSATIONS, headers=ana)).status_code == 403


async def test_start_with_an_empty_brand(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    response = await client.post(CONVERSATIONS, headers=ana)
    assert response.status_code == 201
    started = response.json()
    assert (started["language"], started["started_at"]) == (None, None)
    brand = started["brand"]
    assert brand["status"] == "draft"
    assert brand["main_cuisine"] is None
    assert brand["city"] == {"as_written": "Vic", "standard": "Vic", "market": "other"}
    assert brand["missing_from_concept"] == ["main_cuisine", "food_format", "summary"]

    reopened = (await client.get(f"{CONVERSATIONS}/{started['id']}", headers=ana)).json()
    assert reopened == {**started, "messages": [], "is_replying": False, "can_retry": False}


async def test_unknown_creator(client: httpx.AsyncClient) -> None:
    response = await client.post(CONVERSATIONS, headers={"X-Dev-Creator-Id": str(uuid7())})
    assert (response.status_code, response.json()["code"]) == (404, "creator_not_found")


async def test_list_only_mine_newest_first(client: httpx.AsyncClient) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    first = (await client.post(CONVERSATIONS, headers=ana)).json()
    second = (await client.post(CONVERSATIONS, headers=ana)).json()
    await client.post(CONVERSATIONS, headers=eva)
    assert first["brand"]["id"] != second["brand"]["id"]
    assert (await client.get(CONVERSATIONS, headers=ana)).json() == {"items": [second, first]}


async def test_another_creators_conversation_is_not_found(client: httpx.AsyncClient) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    started = (await client.post(CONVERSATIONS, headers=ana)).json()
    for conversation_id in (started["id"], uuid7()):
        response = await client.get(f"{CONVERSATIONS}/{conversation_id}", headers=eva)
        assert (response.status_code, response.json()["code"]) == (404, "conversation_not_found")


async def test_reopening_shows_only_what_people_read(
    client: httpx.AsyncClient, database: Database
) -> None:
    ana = await new_creator(client)
    started = (await client.post(CONVERSATIONS, headers=ana)).json()
    call = {"type": "tool_use", "id": "t1", "name": "save", "input": {}}
    thinking = {"type": "thinking", "thinking": "private", "signature": "x"}
    async with database.transaction() as session:
        await ConversationRepository(session).add_messages(
            UUID(started["id"]),
            [
                CreatorMessage("Un grec a Vic"),
                SystemNote("internal note"),
                AgentReply((thinking, call)),  # nothing to read
                ActionResults((ActionResult("t1", "internal result"),)),
                AgentReply((thinking, {"type": "text", "text": "Bona idea!"}), text="Bona idea!"),
            ],
            datetime.now(UTC),
        )
    response = await client.get(f"{CONVERSATIONS}/{started['id']}", headers=ana)
    messages = [(m["author"], m["text"]) for m in response.json()["messages"]]
    assert messages == [("creator", "Un grec a Vic"), ("agent", "Bona idea!")]
    assert "private" not in response.text
    assert "internal" not in response.text


async def test_internal_testers_are_marked(client: httpx.AsyncClient, app: FastAPI) -> None:
    for name, internal in (("ana", False), ("eva", True)):
        creator = await new_creator(client, name, internal=internal)
        started = (await client.post(CONVERSATIONS, headers=creator)).json()
        async with app.state.database.transaction() as session:
            ctx = Context.from_state(app.state, session)
            found = await ConversationRepository(ctx.session).get(
                UUID(started["id"]), creator_id=UUID(creator["X-Dev-Creator-Id"])
            )
        assert found.is_internal_test is internal
