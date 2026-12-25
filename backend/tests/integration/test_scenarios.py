"""Acceptance scenarios of the spec (section 10), from the creator to HQ.

The agent's replies are prepared, so these check everything around the agent. Whether the
real one understands the idea is checked by the samples in `evals/`.
"""

import asyncio
import json

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from melio.infra.database import Database
from melio.infra.events import EventRecord
from melio.integrations.llm.fake import PreparedReply
from melio.modules.ai import CreatorMessage, SystemNote
from tests.integration.test_hq_brands import BRANDS
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.integration.test_studio_messages import read_events
from tests.integration.test_turns import finished, leave_after_the_first_piece, start


async def event_types(database: Database) -> list[str]:
    async with database.transaction() as session:
        return list(await session.scalars(select(EventRecord.type).order_by(EventRecord.id)))


async def test_scenario_2_a_fusion_from_someone_who_leaves(
    app: FastAPI, database: Database, live: httpx.AsyncClient, gate: asyncio.Event
) -> None:
    """HQ sees a Greek and Mexican fusion linked to their profile and conversation."""
    ana = await new_creator(live)
    url = await start(live, ana)
    concept = {"language": "en", "main_cuisine": "Greek", "secondary_cuisine": "Mexican"}
    app.state.llm.prepare(
        PreparedReply(text="Love it.", actions=(("save_restaurant_concept", concept),)),
        PreparedReply(text="What would you sell?"),
    )
    idea = "a Greek-Mexican place with funny branding"
    await leave_after_the_first_piece(live, url, ana, idea)
    # They have already gone, and nothing is saved yet.
    [brand] = (await live.get(BRANDS, headers=HQ)).json()["items"]
    assert brand["main_cuisine"] is None

    gate.set()
    await finished(live, url, ana)

    [brand] = (await live.get(BRANDS, headers=HQ)).json()["items"]
    assert brand["main_cuisine"]["value"] == "Greek"
    assert brand["secondary_cuisine"]["value"] == "Mexican"
    assert brand["status"] == "draft"
    assert brand["creator"]["id"] == ana["X-Dev-Creator-Id"]
    opened = (await live.get(f"{BRANDS}/{brand['id']}", headers=HQ)).json()
    assert opened["original_words"] == [idea]
    assert opened["conversation"]["id"] == url.rsplit("/", 1)[1]
    assert [m["text"] for m in opened["conversation"]["messages"]] == [
        idea,
        "Love it.",
        "What would you sell?",
    ]
    assert (await event_types(database))[-3:] == [
        "ConversationStarted",
        "BrandVersionCreated",
        "ConceptIdentified",
    ]


async def test_scenario_3_a_vague_idea(
    app: FastAPI, database: Database, client: httpx.AsyncClient
) -> None:
    """The first question is what kind of food they want to offer."""
    ana = await new_creator(client)
    url = await start(client, ana)
    question = "What kind of food would you like to offer?"
    app.state.llm.prepare(PreparedReply(text=question))
    idea = "I want a restaurant for my followers"
    response = await client.post(f"{url}/messages", headers=ana, json={"text": idea})
    events = read_events(response.text)
    assert "".join(data["text"] for name, data in events if name == "text") == question
    assert [name for name, _ in events if name != "text"] == ["done"]  # no concept was saved

    # What leads the real agent to that question: the rule, and the cuisine as the first gap.
    [request] = app.state.llm.requests
    assert "your first question is what kind of food" in request.instructions
    [message, note] = request.history
    assert message == CreatorMessage(idea)
    assert isinstance(note, SystemNote)
    known = json.loads(note.text.split("\n", 1)[1])
    assert next(iter(known["still_missing"]["written_concept"])) == "main_cuisine"

    # HQ sees the conversation, without a made-up concept.
    [brand] = (await client.get(BRANDS, headers=HQ)).json()["items"]
    assert (brand["main_cuisine"], brand["food_format"]) == (None, None)
    assert brand["conversation_started_at"] is not None
    opened = (await client.get(f"{BRANDS}/{brand['id']}", headers=HQ)).json()
    assert [m["text"] for m in opened["conversation"]["messages"]] == [idea, question]
    assert "ConceptIdentified" not in await event_types(database)
