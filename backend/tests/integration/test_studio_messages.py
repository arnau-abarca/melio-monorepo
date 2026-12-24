"""Sending a message and reading the reply as it is written (task 2.15)."""

import json
from typing import Any
from uuid import uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.settings import Settings
from melio.integrations.llm.claude import AnthropicLlmProvider
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.main import create_llm
from melio.modules.ai import LlmError
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator

CONCEPT = {"main_cuisine": "Greek", "secondary_cuisine": "Mexican", "city": "Vic"}


def read_events(body: str) -> list[tuple[str, Any]]:
    """The events in a stream, as (name, data)."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


@pytest.fixture
def llm(app: FastAPI) -> FakeLlmProvider:
    llm: FakeLlmProvider = app.state.llm
    return llm


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def url(client: httpx.AsyncClient, ana: dict[str, str]) -> str:
    started = (await client.post(CONVERSATIONS, headers=ana)).json()
    return f"{CONVERSATIONS}/{started['id']}"


async def test_streams_the_reply_and_the_concept(
    client: httpx.AsyncClient, llm: FakeLlmProvider, ana: dict[str, str], url: str
) -> None:
    llm.prepare(
        PreparedReply(actions=(("save_restaurant_concept", CONCEPT),)),
        PreparedReply(text="Bona idea!\nQuè hi vendràs?"),
    )
    response = await client.post(f"{url}/messages", headers=ana, json={"text": "Un grec a Vic"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response.text)
    assert [name for name, _ in events] == ["concept_saved", *["text"] * 5, "done"]
    assert "".join(data["text"] for name, data in events if name == "text") == (
        "Bona idea!\nQuè hi vendràs?"
    )
    brand = events[0][1]
    assert (brand["main_cuisine"]["value"], brand["city"]["standard"]) == ("Greek", "Vic")

    reopened = (await client.get(url, headers=ana)).json()
    assert reopened["brand"] == brand
    assert [(m["author"], m["text"]) for m in reopened["messages"]] == [
        ("creator", "Un grec a Vic"),
        ("agent", "Bona idea!\nQuè hi vendràs?"),
    ]


async def test_a_failure_ends_with_an_error_event(
    client: httpx.AsyncClient, llm: FakeLlmProvider, ana: dict[str, str], url: str
) -> None:
    llm.prepare(LlmError("Please try again"))
    response = await client.post(f"{url}/messages", headers=ana, json={"text": "Un grec"})
    assert response.status_code == 200
    error = {"code": "ai_unavailable", "message": "Please try again", "details": {}}
    assert read_events(response.text) == [("error", error)]
    messages = (await client.get(url, headers=ana)).json()["messages"]
    assert [m["text"] for m in messages] == ["Un grec"]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"text": "   "}, "message_empty"),
        ({"text": "a" * 20_001}, "invalid_request"),
        ({}, "invalid_request"),
        ({"text": "Hola", "creator_id": "x"}, "invalid_request"),
    ],
)
async def test_wrong_messages_get_a_normal_error(
    client: httpx.AsyncClient,
    llm: FakeLlmProvider,
    ana: dict[str, str],
    url: str,
    body: dict[str, str],
    code: str,
) -> None:
    response = await client.post(f"{url}/messages", headers=ana, json=body)
    assert (response.status_code, response.json()["code"]) == (422, code)
    assert llm.requests == []


async def test_another_creators_conversation(
    client: httpx.AsyncClient, llm: FakeLlmProvider, url: str
) -> None:
    eva = await new_creator(client, "eva")
    for address in (url, f"{CONVERSATIONS}/{uuid7()}"):
        response = await client.post(f"{address}/messages", headers=eva, json={"text": "Hola"})
        assert (response.status_code, response.json()["code"]) == (404, "conversation_not_found")
    assert llm.requests == []


async def test_the_settings_choose_the_provider(settings: Settings) -> None:
    assert isinstance(create_llm(settings), FakeLlmProvider)
    real = Settings.model_validate(
        {"_env_file": None, "llm_provider": "anthropic", "ANTHROPIC_API_KEY": "test-key"}
    )
    claude = create_llm(real)
    assert isinstance(claude, AnthropicLlmProvider)
    assert claude.model == "claude-opus-5-5"
    await claude.close()
    with pytest.raises(ValueError, match="No price"):
        create_llm(real.model_copy(update={"llm_model": "claude-unknown"}))
