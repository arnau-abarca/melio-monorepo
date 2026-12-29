"""Acceptance scenarios 1, 5 and 8 of the spec: from the first idea to the confirmed brand, and
what HQ gets (task 6.12). Scenario 7 is in `test_scenarios.py`.
"""

from typing import Any

import httpx
from fastapi import FastAPI

from melio.integrations.llm.fake import PreparedReply
from tests.integration.test_accept_concept import accept
from tests.integration.test_choose_logo import choose
from tests.integration.test_confirm_brand import confirm
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_hq_brands import start, write
from tests.integration.test_hq_export import export
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import act, get
from tests.integration.test_studio_conversations import HQ, new_creator
from tests.integration.test_studio_profile import PROFILE

IDEA = "Tacos griegos con mucho humor"
CONCEPT = {
    "language": "es",
    "main_cuisine": "Greek",
    "secondary_cuisine": "Mexican",
    "food_format": "tacos and burritos",
    "summary": "Tacos griegos con humor",
}
BRAND = {
    "name": "Opa Güey",
    "story": "Dos abuelas se encuentran.",
    "tone_of_voice": "Descarado",
    "colors": [{"hex": "#FF6600", "name": "Naranja"}],
    "typography": "Redonda",
    "positioning": "Divertido y rápido",
    "value_proposition": "Dos cocinas en una",
    "add_dishes": [{"name": f"Taco {number}", "price": 10 + number} for number in range(1, 5)],
}


async def creator_from(client: httpx.AsyncClient, name: str, city: str) -> dict[str, str]:
    creator = await new_creator(client, name)
    assert (await client.patch(PROFILE, headers=creator, json={"city": city})).status_code == 200
    return creator


async def from_idea_to_concept(
    app: FastAPI, client: httpx.AsyncClient, creator: dict[str, str]
) -> Any:
    """They write one sentence, and the agent proposes the whole brand."""
    conversation = await start(client, creator)
    app.state.llm.prepare(
        PreparedReply(actions=(("save_restaurant_concept", CONCEPT), ("save_brand_draft", BRAND))),
        PreparedReply(text="¿Qué te parece Opa Güey?"),
    )
    await write(client, creator, conversation, IDEA)
    return conversation


async def the_rest(
    app: FastAPI, client: httpx.AsyncClient, creator: dict[str, str], conversation: Any
) -> None:
    """All that a creator still has to do before confirming."""
    brand_id = conversation["brand"]["id"]
    assert (await accept(client, creator, brand_id)).status_code == 200
    await make(app)
    second_logo = (await get(client, creator, brand_id))["images"][1]
    assert (second_logo["kind"], second_logo["status"]) == ("logo", "ready")
    chosen = await choose(client, creator, conversation, second_logo["file_id"])
    assert chosen.status_code == 200
    await act(app, client, creator, conversation, ("set_desired_earnings", {"amount": 1.5}))
    audience = {"follower_range": "10k_to_50k", "main_audience": {"city": "Barcelona"}}
    answered = await client.patch(PROFILE, headers=creator, json=audience)
    assert answered.status_code == 200


async def test_scenario_1_from_an_idea_to_a_brand_that_hq_finds_and_exports(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    ana = await creator_from(client, "ana", "bcn")
    conversation = await from_idea_to_concept(app, client, ana)
    brand_id = conversation["brand"]["id"]
    await the_rest(app, client, ana, conversation)
    confirmed = await confirm(client, ana, brand_id)
    assert (confirmed.status_code, confirmed.json()["status"]) == (200, "confirmed")

    # Another one that must not be among what HQ looks for.
    await from_idea_to_concept(app, client, await creator_from(client, "eva", "Madrid"))

    wanted = {"city": "Barcelona", "cuisine": "Mexican", "status": "confirmed"}
    page = (await client.get(HQ_BRANDS, headers=HQ, params=wanted)).json()
    [found] = page["items"]
    assert (found["id"], found["creator"]["email"]) == (brand_id, "ana@example.com")
    assert found["city"] == {"as_written": "bcn", "standard": "Barcelona", "market": "barcelona"}

    opened = (await client.get(f"{HQ_BRANDS}/{brand_id}", headers=HQ)).json()
    assert opened["original_words"] == [IDEA]
    assert opened["conversation"]["messages"][0]["text"] == IDEA
    logo = next(one for one in opened["images"] if one["file_id"] == opened["logo_file_id"])
    downloaded = await client.get(logo["download_link"], headers=HQ)
    assert (downloaded.status_code, downloaded.headers["content-type"]) == (200, "image/png")
    assert opened["events"][-1]["type"] == "BrandConfirmed"

    [row] = await export(client, **wanted)
    assert (row["Brand ID"], row["Brand"], row["Status"]) == (brand_id, "Opa Güey", "confirmed")
    assert (row["City"], row["Market"]) == ("Barcelona", "barcelona")
    assert (row["Main cuisine"], row["Secondary cuisine"]) == ("Greek", "Mexican")
    assert (row["Dishes"], row["Logo chosen"]) == ("4", "yes")
    dishes = await export(client, level="dish", **wanted)
    assert [dish["Dish"] for dish in dishes] == ["Taco 1", "Taco 2", "Taco 3", "Taco 4"]


async def test_scenario_5_a_creator_from_valencia(app: FastAPI, client: httpx.AsyncClient) -> None:
    """They complete it all the same, and the brand is under `other` with its real city."""
    pau = await creator_from(client, "pau", "València")
    conversation = await from_idea_to_concept(app, client, pau)
    brand_id = conversation["brand"]["id"]
    await the_rest(app, client, pau, conversation)
    assert (await confirm(client, pau, brand_id)).status_code == 200

    page = (await client.get(HQ_BRANDS, headers=HQ, params={"city": "Valencia"})).json()
    [found] = page["items"]
    assert (found["id"], found["status"]) == (brand_id, "confirmed")
    assert found["city"] == {"as_written": "València", "standard": "Valencia", "market": "other"}
    [row] = await export(client, city="Valencia")
    assert (row["Brand ID"], row["City"], row["Market"]) == (brand_id, "Valencia", "other")


async def test_scenario_8_confirming_too_early(app: FastAPI, client: httpx.AsyncClient) -> None:
    """It is refused with the list of what is missing. Once that is done, it is confirmed."""
    ana = await creator_from(client, "ana", "Barcelona")
    conversation = await from_idea_to_concept(app, client, ana)
    brand_id = conversation["brand"]["id"]
    refused = await confirm(client, ana, brand_id)
    assert (refused.status_code, refused.json()["code"]) == (409, "brand_incomplete")
    missing = refused.json()["details"]["missing"]
    assert [item["code"] for item in missing] == ["desired_earnings", "logo", "audience"]
    assert all(item["label"] for item in missing)  # for people
    assert (await get(client, ana, brand_id))["status"] == "draft"
    assert await export(client, status="confirmed") == []

    await the_rest(app, client, ana, conversation)
    assert (await confirm(client, ana, brand_id)).status_code == 200
