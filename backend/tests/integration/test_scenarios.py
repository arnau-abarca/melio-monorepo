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
from tests.integration.test_hq_brands import start as start_brand
from tests.integration.test_hq_export import export
from tests.integration.test_studio_brands import act, euros, get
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
    assert (await event_types(database))[-4:] == [
        "ConversationStarted",
        "BrandVersionCreated",
        "ConceptIdentified",
        "BrandViewed",  # by HQ, just now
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


MENU = {
    "name": "Forn Canalla",
    "add_dishes": [
        {"name": "Margherita", "price": 10},
        {"name": "Diavola", "price": 12.5},
        {"name": "Quattro formaggi", "price": 13},
        {"name": "Calzone", "price": 12},
    ],
}


async def test_scenario_6_a_dish_and_its_price_change(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """The new version is shown and the earlier one is kept."""
    ana = await new_creator(client)
    conversation = await start_brand(client, ana)
    brand_id = conversation["brand"]["id"]
    await act(app, client, ana, conversation, ("save_brand_draft", MENU))
    before = await get(client, ana, brand_id)

    change = {"dish": "Diavola", "new_name": "Diavola with honey", "price": 14, "stated": ["price"]}
    await act(app, client, ana, conversation, ("save_brand_draft", {"change_dishes": [change]}))

    now = await get(client, ana, brand_id)
    assert (before["version"], now["version"]) == (1, 2)
    old, new = before["dishes"][1], now["dishes"][1]
    assert (old["name"], old["price"]) == ("Diavola", euros(1250))
    assert (new["name"], new["price"]) == ("Diavola with honey", euros(1400))
    assert new["id"] == old["id"]
    assert "price" not in new["estimated_fields"]  # the creator chose it
    # Nothing else on the menu moved, and the average follows the new price.
    assert [d for d in now["dishes"] if d != new] == [d for d in before["dishes"] if d != old]
    assert before["average_dish_price"] == euros(1188)
    assert now["average_dish_price"] == euros(1225)

    # The creator and HQ both see the two versions, each one as it was.
    versions = (await get(client, ana, f"{brand_id}/versions"))["items"]
    assert [version["number"] for version in versions] == [2, 1]
    assert [version["brand"]["dishes"] for version in versions] == [now["dishes"], before["dishes"]]
    in_hq = (await client.get(f"{BRANDS}/{brand_id}", headers=HQ)).json()
    assert in_hq["dishes"] == now["dishes"]
    assert in_hq["versions"] == versions


async def test_scenario_7_desired_earnings_for_the_menu_and_one_dish(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """€1.50 per dish and €2 for one of them. HQ sees both amounts, also in its export."""
    ana = await new_creator(client)
    conversation = await start_brand(client, ana)
    brand_id = conversation["brand"]["id"]
    await act(app, client, ana, conversation, ("save_brand_draft", MENU))
    await act(app, client, ana, conversation, ("set_desired_earnings", {"amount": 1.5}))
    only_one = {"amount": 2, "dish": "Margherita"}
    await act(app, client, ana, conversation, ("set_desired_earnings", only_one))

    async def earnings() -> list[tuple[str, int, bool, float]]:
        """As the creator sees them, after checking that HQ sees the same."""
        brand = await get(client, ana, brand_id)
        in_hq = (await client.get(f"{BRANDS}/{brand_id}", headers=HQ)).json()
        for seen in (brand, in_hq):
            assert seen["desired_earnings"] == {"answer": "amount", "amount": euros(150)}
        assert in_hq["dishes"] == brand["dishes"]
        return [
            (
                dish["name"],
                dish["desired_earnings"]["amount_minor"],
                dish["has_own_earnings"],
                dish["earnings_percentage"],
            )
            for dish in brand["dishes"]
        ]

    others = [
        ("Diavola", 150, False, 12.0),
        ("Quattro formaggi", 150, False, 11.5),
        ("Calzone", 150, False, 12.5),
    ]
    assert await earnings() == [("Margherita", 200, True, 20.0), *others]

    # A new price keeps the amount, and only the percentage changes (FR-21).
    change = {"change_dishes": [{"dish": "Margherita", "price": 8}]}
    await act(app, client, ana, conversation, ("save_brand_draft", change))
    assert await earnings() == [("Margherita", 200, True, 25.0), *others]

    [row] = await export(client)
    assert row["Desired earnings per dish sold, not agreed (€)"] == "1,50"
    dishes = await export(client, level="dish")
    assert [
        (
            dish["Dish"],
            dish["Desired earnings per dish sold, not agreed (€)"],
            dish["Own amount for this dish"],
            dish["Desired earnings (% of the price)"],
        )
        for dish in dishes
    ] == [
        ("Margherita", "2,00", "yes", "25,0"),
        ("Diavola", "1,50", "no", "12,0"),
        ("Quattro formaggi", "1,50", "no", "11,5"),
        ("Calzone", "1,50", "no", "12,5"),
    ]
