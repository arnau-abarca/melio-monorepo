"""The brand confirmation rate, where creators stop and what the AI costs (task 6.11)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.database import Database
from melio.kernel.clock import FixedClock
from melio.modules.ai import TokenUsage
from melio.modules.ai.domain.conversation import AiRun, RunResult
from melio.modules.ai.domain.images import ImageJob, ImageKind
from melio.modules.ai.infrastructure.images import ImageJobRepository
from melio.modules.ai.infrastructure.repository import ConversationRepository
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_hq_brands import start, write
from tests.integration.test_studio_brands import act
from tests.integration.test_studio_conversations import HQ, new_creator

RATE = "/v1/hq/metrics/brand-confirmation-rate"
START = datetime(2027, 1, 1, 9, 0, tzinfo=UTC)
NOTHING = {
    "started": 0,
    "concept_identified": 0,
    "concept_accepted": 0,
    "confirmed": 0,
    "ai_cost_micro_usd": 0,
    "ai_cost_per_conversation_micro_usd": None,
    "ai_cost_per_confirmed_brand_micro_usd": None,
}


def after(app: FastAPI, **time: float) -> None:
    """It is this long after the start."""
    app.state.clock = FixedClock(START + timedelta(**time))


@pytest.fixture
async def ana(app: FastAPI, client: httpx.AsyncClient) -> dict[str, str]:
    after(app, days=0)
    return await new_creator(client)


async def metrics(client: httpx.AsyncClient) -> Any:
    response = await client.get(RATE, headers=HQ)
    assert response.status_code == 200
    return response.json()


def stages(group: Any) -> tuple[int, int, int, int]:
    names = ("started", "concept_identified", "concept_accepted", "confirmed")
    first, second, third, last = (group[name] for name in names)
    return first, second, third, last


async def confirmed_after(
    app: FastAPI, client: httpx.AsyncClient, creator: dict[str, str], **time: float
) -> None:
    after(app, days=0)
    brand_id = (await ready_to_confirm(app, client, creator))["brand"]["id"]
    after(app, **time)
    assert (await confirm(client, creator, brand_id)).status_code == 200


async def test_day_13_counts_and_day_15_does_not(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    await confirmed_after(app, client, ana, days=13)
    await confirmed_after(app, client, ana, days=15)
    found = await metrics(client)
    assert (found["days_to_confirm"], found["confirmation_percentage"]) == (14, 50.0)
    assert found["completed"]["confirmed_in_time"] == 1
    assert stages(found["completed"]) == (2, 2, 2, 2)  # the late one is confirmed all the same
    assert found["recent"] == NOTHING


async def test_the_last_moment_of_day_14(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    await confirmed_after(app, client, ana, days=14)
    await confirmed_after(app, client, ana, days=14, seconds=1)
    assert (await metrics(client))["completed"]["confirmed_in_time"] == 1


async def test_recent_conversations_are_apart(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    """Whether they are confirmed or not, until their 14 days are over."""
    await confirmed_after(app, client, ana, days=1)
    after(app, days=2)
    await write(client, ana, await start(client, ana), "Hola")

    after(app, days=13, hours=23)
    found = await metrics(client)
    assert found["confirmation_percentage"] is None
    assert found["completed"] == NOTHING | {"confirmed_in_time": 0}
    assert stages(found["recent"]) == (2, 1, 1, 1)

    after(app, days=14)
    found = await metrics(client)
    assert found["confirmation_percentage"] == 100.0
    assert stages(found["completed"]) == (1, 1, 1, 1)
    assert stages(found["recent"]) == (1, 0, 0, 0)

    after(app, days=16)
    found = await metrics(client)
    assert found["confirmation_percentage"] == 50.0
    assert found["recent"] == NOTHING


async def test_the_14_days_count_from_the_first_message(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    conversation = await start(client, ana)
    after(app, days=20)
    assert (await metrics(client))["completed"]["started"] == 0  # opened, but nobody wrote
    await write(client, ana, conversation, "Hola")
    after(app, days=30)
    found = await metrics(client)
    assert (found["completed"]["started"], found["recent"]["started"]) == (0, 1)


async def test_where_creators_stop(
    app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]
) -> None:
    await write(client, ana, await start(client, ana), "Hola")
    conversation = await start(client, ana)
    for cuisine in ("Greek", "Thai"):  # a change of mind is still one conversation
        concept = {"language": "en", "main_cuisine": cuisine}
        await act(app, client, ana, conversation, ("save_restaurant_concept", concept))
    only_a_format = {"language": "en", "food_format": "bowls"}
    await act(
        app, client, ana, await start(client, ana), ("save_restaurant_concept", only_a_format)
    )
    accepted = await complete_brand(app, client, ana)
    assert (await accept(client, ana, accepted["brand"]["id"])).status_code == 200
    await confirmed_after(app, client, ana, days=3)
    after(app, days=14)
    found = await metrics(client)
    assert stages(found["completed"]) == (5, 3, 2, 1)
    assert found["confirmation_percentage"] == 20.0


async def test_internal_testers_are_left_out(app: FastAPI, client: httpx.AsyncClient) -> None:
    after(app, days=0)
    tester = await new_creator(client, "tester", internal=True)
    await confirmed_after(app, client, tester, days=1)
    after(app, days=20)
    await write(client, tester, await start(client, tester), "Hola")
    found = await metrics(client)
    assert found == {
        "days_to_confirm": 14,
        "confirmation_percentage": None,
        "completed": NOTHING | {"confirmed_in_time": 0},
        "recent": NOTHING,
    }


async def spend(database: Database, conversation: Any, *, run: int, image: int) -> None:
    async with database.transaction() as session:
        await ConversationRepository(session).add_run(
            AiRun(
                id=uuid7(),
                conversation_id=UUID(conversation["id"]),
                model="claude-opus-5-5",
                instructions_version="brand_builder_v1",
                actions=(),
                usage=TokenUsage(),
                cost_micro_usd=run,
                duration_ms=1,
                result=RunResult.COMPLETED,
                created_at=START,
            )
        )
        job = ImageJob(
            id=uuid7(),
            conversation_id=UUID(conversation["id"]),
            brand_id=UUID(conversation["brand"]["id"]),
            kind=ImageKind.MAIN,
            cost_micro_usd=image,
            created_at=START,
        )
        await ImageJobRepository(session).add([job])


async def test_the_cost_of_the_ai(
    app: FastAPI, client: httpx.AsyncClient, database: Database, ana: dict[str, str]
) -> None:
    confirmed = await ready_to_confirm(app, client, ana)
    assert (await confirm(client, ana, confirmed["brand"]["id"])).status_code == 200
    stopped = await start(client, ana)
    await write(client, ana, stopped, "Hola")
    paula = await new_creator(client, "paula", internal=True)
    tester = await start(client, paula)
    await write(client, paula, tester, "Hola")
    for conversation, run, image in ((confirmed, 700_000, 200_000), (stopped, 100_001, 0)):
        await spend(database, conversation, run=run, image=image)
    await spend(database, tester, run=5_000_000, image=0)

    after(app, days=14)
    completed = (await metrics(client))["completed"]
    assert completed["ai_cost_micro_usd"] == 1_000_001
    assert completed["ai_cost_per_conversation_micro_usd"] == 500_000
    # What it takes to get one confirmed brand, including the conversation that stopped.
    assert completed["ai_cost_per_confirmed_brand_micro_usd"] == 1_000_001


async def test_creators_cannot_see_it(client: httpx.AsyncClient, ana: dict[str, str]) -> None:
    assert (await client.get(RATE, headers=ana)).status_code == 401
