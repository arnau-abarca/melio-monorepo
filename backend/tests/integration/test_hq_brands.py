"""HQ lists brands and opens one with everything about it (tasks 2.21, 2.22 and 3.12)."""

from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.kernel.clock import FixedClock
from melio.modules.ai import TokenUsage
from melio.modules.ai.domain.conversation import AiRun, RunResult
from melio.modules.ai.infrastructure.repository import ConversationRepository
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator

BRANDS = "/v1/hq/brands"
CONCEPT = {
    "language": "ca",
    "main_cuisine": "Greek",
    "secondary_cuisine": "Mexican",
    "summary": "Un grec-mexicà divertit",
}


@pytest.fixture
def llm(app: FastAPI) -> FakeLlmProvider:
    llm: FakeLlmProvider = app.state.llm
    return llm


async def start(client: httpx.AsyncClient, creator: dict[str, str]) -> dict[str, Any]:
    started: dict[str, Any] = (await client.post(CONVERSATIONS, headers=creator)).json()
    return started


async def write(
    client: httpx.AsyncClient, creator: dict[str, str], conversation: dict[str, Any], text: str
) -> None:
    url = f"{CONVERSATIONS}/{conversation['id']}/messages"
    assert (await client.post(url, headers=creator, json={"text": text})).is_success


async def test_finds_a_brand_that_only_has_a_concept(
    client: httpx.AsyncClient, llm: FakeLlmProvider
) -> None:
    ana = await new_creator(client, internal=True)
    conversation = await start(client, ana)
    llm.prepare(
        PreparedReply(actions=(("save_restaurant_concept", CONCEPT),)),
        PreparedReply(text="Bona idea!"),
    )
    await write(client, ana, conversation, "Un grec-mexicà amb humor")

    page = (await client.get(BRANDS, headers=HQ)).json()
    assert page["next_before"] is None
    [brand] = page["items"]
    assert brand["id"] == conversation["brand"]["id"]
    assert brand["status"] == "draft"
    assert brand["main_cuisine"] == {"value": "Greek", "description": None}
    assert brand["secondary_cuisine"] == {"value": "Mexican", "description": None}
    assert brand["food_format"] is None
    assert brand["missing_from_concept"] == ["food_format"]
    assert brand["city"] == {"as_written": "Vic", "standard": "Vic", "market": "other"}
    assert brand["created_at"]
    assert brand["conversation_started_at"]
    assert brand["creator"] == {
        "id": ana["X-Dev-Creator-Id"],
        "email": "ana@example.com",
        "social_account": {"platform": "tiktok", "handle": "ana"},
        "name": None,
        "is_internal_tester": True,
    }

    opened = (await client.get(f"{BRANDS}/{brand['id']}", headers=HQ)).json()
    assert opened | brand == opened  # everything in the list, and more
    assert opened["original_words"] == ["Un grec-mexicà amb humor"]
    assert opened["conversation"]["id"] == conversation["id"]
    assert opened["conversation"]["language"] == "ca"
    # Not our internal notes, nor the actions
    assert [(m["author"], m["text"]) for m in opened["conversation"]["messages"]] == [
        ("creator", "Un grec-mexicà amb humor"),
        ("agent", "Bona idea!"),
    ]


async def test_a_creator_who_never_wrote(client: httpx.AsyncClient) -> None:
    conversation = await start(client, await new_creator(client))
    [brand] = (await client.get(BRANDS, headers=HQ)).json()["items"]
    assert (brand["main_cuisine"], brand["conversation_started_at"]) == (None, None)
    opened = (await client.get(f"{BRANDS}/{brand['id']}", headers=HQ)).json()
    assert opened["original_words"] == []
    assert (opened["dishes"], opened["versions"], opened["version"]) == ([], [], 0)
    assert opened["conversation"]["id"] == conversation["id"]
    assert opened["conversation"]["messages"] == []
    assert opened["conversation"]["ai_cost_micro_usd"] == 0


async def test_the_whole_brand_with_its_versions(
    client: httpx.AsyncClient, llm: FakeLlmProvider
) -> None:
    ana = await new_creator(client)
    conversation = await start(client, ana)
    dishes = [
        {"name": "Gyro taco", "main_ingredients": ["pork"], "price": 12.5, "stated": ["name"]},
        {"name": "Bowl", "description": "With feta", "price": 10},
    ]
    draft = {
        "name": "Opa Güey",
        "story": "Two grandmothers meet.",
        "tone_of_voice": "Cheeky",
        "colors": [{"hex": "#FF6600"}],
        "typography": "Rounded",
        "logo_idea": "A taco with a moustache",
        "packaging_idea": "A sticker on a kraft box",
        "target_customer": "Students",
        "positioning": "Fun and quick",
        "value_proposition": "Two cuisines in one",
        "equipment": [{"value": "fryer"}],
        "techniques": ["frying"],
        "complexity": {"level": "medium", "reason": "Two sauces"},
        "stated": ["name"],
        "add_dishes": dishes,
    }
    change = {"change_dishes": [{"dish": "Gyro taco", "price": 15}]}
    llm.prepare(
        PreparedReply(
            actions=(
                ("save_restaurant_concept", CONCEPT),
                ("save_brand_draft", draft),
                ("set_desired_earnings", {"amount": 1.5}),
                ("set_desired_earnings", {"amount": 2, "dish": "Bowl"}),
                ("save_brand_draft", change),
            )
        ),
        PreparedReply(text="Fet!"),
    )
    await write(client, ana, conversation, "Fes-ho tot")

    brand_id = conversation["brand"]["id"]
    opened = (await client.get(f"{BRANDS}/{brand_id}", headers=HQ)).json()
    assert opened["identity"] == {
        "name": "Opa Güey",
        "story": "Two grandmothers meet.",
        "tone_of_voice": "Cheeky",
        "colors": [{"hex": "#FF6600", "name": None}],
        "typography": "Rounded",
        "logo_idea": "A taco with a moustache",
        "packaging_idea": "A sticker on a kraft box",
    }
    assert opened["strategy"] == {
        "target_customer": "Students",
        "positioning": "Fun and quick",
        "value_proposition": "Two cuisines in one",
    }
    assert opened["production"] == {
        "equipment": [{"value": "fryer", "description": None}],
        "techniques": ["frying"],
        "complexity": {"level": "medium", "reason": "Two sauces"},
    }
    assert "name" not in opened["estimated_fields"]
    assert "story" in opened["estimated_fields"]

    def euros(cents: int) -> dict[str, Any]:
        return {"amount_minor": cents, "currency": "EUR"}

    taco, bowl = opened["dishes"]
    assert (taco["price"], taco["desired_earnings"], taco["earnings_percentage"]) == (
        euros(1500), euros(150), 10.0,
    )  # fmt: skip
    assert (bowl["description"], bowl["desired_earnings"], bowl["has_own_earnings"]) == (
        "With feta", euros(200), True,
    )  # fmt: skip
    assert opened["average_dish_price"] == euros(1250)
    assert opened["desired_earnings"] == {"answer": "amount", "amount": euros(150)}

    versions = opened["versions"]
    assert versions[0]["brand"]["identity"] == opened["identity"]
    assert [v["number"] for v in versions] == [5, 4, 3, 2, 1]
    assert opened["version"] == 5
    assert [v["brand"]["dishes"][0]["price"] for v in versions[:2]] == [euros(1500), euros(1250)]

    # The same brand, missing items and versions as the creator sees.
    mine = (await client.get(f"/v1/studio/brands/{brand_id}", headers=ana)).json()
    assert mine["images"] == []  # with images, HQ has other links: see test_hq_whole_brand.py
    assert opened | mine == opened
    history = (await client.get(f"/v1/studio/brands/{brand_id}/versions", headers=ana)).json()
    assert versions == history["items"]


async def test_all_creators_a_page_at_a_time(client: httpx.AsyncClient) -> None:
    ana, eva = await new_creator(client), await new_creator(client, "eva")
    started = [(await start(client, c))["brand"]["id"] for c in (ana, eva, ana, eva, ana)]
    seen: list[tuple[str, str]] = []
    params: dict[str, Any] = {"limit": 2}
    pages = 0
    while True:
        page = (await client.get(BRANDS, headers=HQ, params=params)).json()
        seen += [(b["id"], b["creator"]["email"]) for b in page["items"]]
        pages += 1
        if page["next_before"] is None:
            break
        params["before"] = page["next_before"]
    assert pages == 3
    emails = [f"{name}@example.com" for name in ("ana", "eva", "ana", "eva", "ana")]
    assert seen == list(zip(started, emails, strict=True))[::-1]


async def test_no_brands_yet(client: httpx.AsyncClient) -> None:
    page = (await client.get(BRANDS, headers=HQ)).json()
    assert page == {"items": [], "next_before": None}


async def test_unknown_brand(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{BRANDS}/{uuid7()}", headers=HQ)
    assert (response.status_code, response.json()["code"]) == (404, "brand_not_found")


async def test_creators_cannot_use_them(client: httpx.AsyncClient) -> None:
    ana = await new_creator(client)
    brand_id = (await start(client, ana))["brand"]["id"]
    for url in (BRANDS, f"{BRANDS}/{brand_id}"):
        assert (await client.get(url, headers=ana)).status_code == 401


async def test_the_cost_is_the_sum_of_the_runs(
    client: httpx.AsyncClient, database: Database, clock: FixedClock
) -> None:
    ana = await new_creator(client)
    first, second = await start(client, ana), await start(client, ana)
    runs = (
        (first, 6_321, RunResult.COMPLETED),
        (first, 4_010, RunResult.FAILED),  # a failed turn costs money too
        (second, 500, RunResult.COMPLETED),
    )
    async with database.transaction() as session:
        for conversation, cost, result in runs:
            await ConversationRepository(session).add_run(
                AiRun(
                    id=uuid7(),
                    conversation_id=UUID(conversation["id"]),
                    model="claude-opus-5-5",
                    instructions_version="brand_builder_v1",
                    actions=(),
                    usage=TokenUsage(),
                    cost_micro_usd=cost,
                    duration_ms=1,
                    result=result,
                    created_at=clock.now(),
                )
            )
    for conversation, total in ((first, 10_331), (second, 500)):
        opened = (await client.get(f"{BRANDS}/{conversation['brand']['id']}", headers=HQ)).json()
        assert opened["conversation"]["ai_cost_micro_usd"] == total
