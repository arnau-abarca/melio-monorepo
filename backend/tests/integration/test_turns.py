"""Turns finish without the creator, and one at a time (task 2.16).

These use a real server, because leaving halfway needs a real connection.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.kernel.errors import ConflictError
from melio.modules.ai import TextPiece, TurnRequest, TurnResult
from melio.modules.ai.agent import TurnDone, TurnFailed
from melio.modules.ai.turns import TurnRunner
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator
from tests.integration.test_studio_messages import read_events

CONCEPT = {
    "language": "ca",
    "main_cuisine": "Greek",
    "secondary_cuisine": "Mexican",
    "city": "Vic",
}
SAVE = PreparedReply(text="Un moment.", actions=(("save_restaurant_concept", CONCEPT),))


@pytest.fixture
def gate(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    """The assistant stops after its first word until the gate opens."""
    gate = asyncio.Event()
    play = FakeLlmProvider.stream_turn

    async def stream_turn(
        self: FakeLlmProvider, request: TurnRequest
    ) -> AsyncIterator[TextPiece | TurnResult]:
        async for item in play(self, request):
            yield item
            await gate.wait()

    monkeypatch.setattr(FakeLlmProvider, "stream_turn", stream_turn)
    return gate


@pytest.fixture
async def live(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error", lifespan="off"))
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:  # noqa: ASYNC110 - Uvicorn has no event for this
            await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
        yield client
    server.should_exit = True
    await serving


async def start(client: httpx.AsyncClient, creator: dict[str, str]) -> str:
    started = (await client.post(CONVERSATIONS, headers=creator)).json()
    return f"{CONVERSATIONS}/{started['id']}"


async def leave_after_the_first_piece(
    client: httpx.AsyncClient, url: str, creator: dict[str, str], text: str
) -> None:
    body = {"text": text}
    async with client.stream("POST", f"{url}/messages", headers=creator, json=body) as response:
        assert response.status_code == 200
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                return


async def finished(client: httpx.AsyncClient, url: str, creator: dict[str, str]) -> Any:
    async with asyncio.timeout(5):
        while True:
            found = (await client.get(url, headers=creator)).json()
            if not found["is_replying"]:
                return found
            await asyncio.sleep(0.02)


async def test_the_turn_finishes_when_the_creator_leaves(
    app: FastAPI, live: httpx.AsyncClient, gate: asyncio.Event
) -> None:
    ana = await new_creator(live)
    url = await start(live, ana)
    app.state.llm.prepare(SAVE, PreparedReply(text="Bona idea! Hi ha nom?"))
    await leave_after_the_first_piece(live, url, ana, "Un grec-mexicà a Vic")

    halfway = (await live.get(url, headers=ana)).json()
    assert halfway["is_replying"] is True
    assert halfway["brand"]["main_cuisine"] is None

    gate.set()
    found = await finished(live, url, ana)
    assert found["brand"]["main_cuisine"]["value"] == "Greek"
    assert found["brand"]["city"]["standard"] == "Vic"
    assert [m["text"] for m in found["messages"]] == [
        "Un grec-mexicà a Vic",
        "Un moment.",
        "Bona idea! Hi ha nom?",
    ]


async def test_one_turn_at_a_time_in_each_conversation(
    app: FastAPI, live: httpx.AsyncClient, gate: asyncio.Event
) -> None:
    ana, eva = await new_creator(live), await new_creator(live, "eva")
    url = await start(live, ana)
    app.state.llm.prepare(PreparedReply(text="Un dos"))
    await leave_after_the_first_piece(live, url, ana, "Primer")

    second = await live.post(f"{url}/messages", headers=ana, json={"text": "Segon"})
    assert (second.status_code, second.json()["code"]) == (409, "reply_in_progress")
    retry = await live.post(f"{url}/retry", headers=ana)
    assert (retry.status_code, retry.json()["code"]) == (409, "reply_in_progress")
    # Another creator does not learn that it exists.
    other = await live.post(f"{url}/messages", headers=eva, json={"text": "Hola"})
    assert (other.status_code, other.json()["code"]) == (404, "conversation_not_found")

    # Other conversations are not held up, not even the same creator's.
    gate.set()
    app.state.llm.prepare(PreparedReply(text="Hola"))
    another = await start(live, ana)
    response = await live.post(f"{another}/messages", headers=ana, json={"text": "Un altre"})
    assert read_events(response.text)[-1] == ("done", {})

    found = await finished(live, url, ana)
    assert [m["text"] for m in found["messages"]] == ["Primer", "Un dos"]  # "Segon" was not saved
    app.state.llm.prepare(PreparedReply(text="Ara sí"))
    third = await live.post(f"{url}/messages", headers=ana, json={"text": "Tercer"})
    assert read_events(third.text)[-1] == ("done", {})


async def test_two_messages_at_the_same_moment(
    app: FastAPI, client: httpx.AsyncClient, gate: asyncio.Event
) -> None:
    ana = await new_creator(client)
    url = await start(client, ana)
    app.state.llm.prepare(*[PreparedReply(text="Hola")] * 2)
    turns: TurnRunner = app.state.turns
    sent = [
        turns.send_message(
            UUID(url.rsplit("/", 1)[1]), text, creator_id=UUID(ana["X-Dev-Creator-Id"])
        )
        for text in ("Un", "Dos")
    ]
    results = await asyncio.gather(*sent, return_exceptions=True)
    [error] = [r for r in results if isinstance(r, BaseException)]
    assert isinstance(error, ConflictError)
    [events] = [r for r in results if not isinstance(r, BaseException)]
    gate.set()  # the first reply was still open until now
    assert [e async for e in events][-1] == TurnDone()


async def test_a_rejected_message_does_not_leave_it_busy(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    ana = await new_creator(client)
    url = await start(client, ana)
    wrong = await client.post(f"{url}/messages", headers=ana, json={"text": "  "})
    assert wrong.status_code == 422
    app.state.llm.prepare(PreparedReply(text="Hola"))
    right = await client.post(f"{url}/messages", headers=ana, json={"text": "Hola"})
    assert read_events(right.text)[-1] == ("done", {})


@pytest.mark.parametrize("in_time", [True, False])
async def test_stopping_the_server(
    app: FastAPI, client: httpx.AsyncClient, gate: asyncio.Event, in_time: bool
) -> None:
    ana = await new_creator(client)
    url = await start(client, ana)
    app.state.llm.prepare(PreparedReply(text="Bona idea"))
    turns: TurnRunner = app.state.turns
    conversation_id = UUID(url.rsplit("/", 1)[1])
    events = await turns.send_message(
        conversation_id, "Un grec", creator_id=UUID(ana["X-Dev-Creator-Id"])
    )
    assert await anext(events) == TextPiece("Bona")
    if in_time:
        gate.set()
    await turns.close(wait=5 if in_time else 0.05)

    last = [event async for event in events][-1]
    assert isinstance(last, TurnDone if in_time else TurnFailed)
    assert not turns.is_replying(conversation_id)
    messages = (await client.get(url, headers=ana)).json()["messages"]
    assert [m["text"] for m in messages] == (["Un grec", "Bona idea"] if in_time else ["Un grec"])
