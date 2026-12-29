"""Everything a creator does restarts the 12 months of FR-34 (task 7.4)."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.context import context_opener
from melio.integrations.llm.fake import PreparedReply
from melio.kernel.clock import FixedClock
from melio.modules import partners
from melio.modules.ai import ImageError, LlmError
from tests.files import image
from tests.integration.test_accept_concept import accept, complete_brand
from tests.integration.test_choose_logo import choose, upload
from tests.integration.test_confirm_brand import confirm, ready_to_confirm
from tests.integration.test_make_images import make
from tests.integration.test_studio_brands import BRANDS, get
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator
from tests.integration.test_studio_files import attach
from tests.integration.test_studio_profile import PROFILE

type Act = Callable[[], Awaitable[httpx.Response]]
type Prepare = Callable[[FastAPI, httpx.AsyncClient, dict[str, str]], Awaitable[Act]]


async def start(client: httpx.AsyncClient, ana: dict[str, str]) -> Any:
    return (await client.post(CONVERSATIONS, headers=ana)).json()


async def correct_profile(_: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    return lambda: client.patch(PROFILE, headers=ana, json={"city": "Vic"})


async def accept_privacy(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    body = {"version": app.state.settings.privacy_notice_version}
    return lambda: client.post(f"{PROFILE}/privacy-acceptance", headers=ana, json=body)


async def start_conversation(_: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    return lambda: client.post(CONVERSATIONS, headers=ana)


async def attach_file(_: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    url = f"{CONVERSATIONS}/{(await start(client, ana))['id']}"
    return lambda: attach(client, ana, url, image(), "photo.png")


async def send_message(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    url = f"{CONVERSATIONS}/{(await start(client, ana))['id']}/messages"
    app.state.llm.prepare(PreparedReply(text="Hola"))
    return lambda: client.post(url, headers=ana, json={"text": "Hola"})


async def retry_reply(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    url = f"{CONVERSATIONS}/{(await start(client, ana))['id']}"
    app.state.llm.prepare(LlmError("Not available"), PreparedReply(text="Hola"))
    await client.post(f"{url}/messages", headers=ana, json={"text": "Hola"})
    return lambda: client.post(f"{url}/retry", headers=ana)


async def accept_concept(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]
    return lambda: accept(client, ana, brand_id)


async def accept_again(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    act = await accept_concept(app, client, ana)
    assert (await act()).is_success
    return act


async def retry_image(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    brand_id = (await complete_brand(app, client, ana))["brand"]["id"]
    assert (await accept(client, ana, brand_id)).is_success
    app.state.images.prepare(ImageError("Not available"))
    await make(app)
    [failed] = [i for i in (await get(client, ana, brand_id))["images"] if i["status"] == "failed"]
    return lambda: client.post(f"{BRANDS}/{brand_id}/images/{failed['id']}/retry", headers=ana)


async def choose_logo(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    conversation = await complete_brand(app, client, ana)
    logo = await upload(client, ana, conversation)
    return lambda: choose(client, ana, conversation, logo)


async def confirm_brand(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    brand_id = (await ready_to_confirm(app, client, ana))["brand"]["id"]
    return lambda: confirm(client, ana, brand_id)


async def confirm_again(app: FastAPI, client: httpx.AsyncClient, ana: dict[str, str]) -> Act:
    act = await confirm_brand(app, client, ana)
    assert (await act()).is_success
    return act


ACTIONS: dict[str, list[Prepare]] = {
    "PATCH /v1/studio/profile": [correct_profile],
    "POST /v1/studio/profile/privacy-acceptance": [accept_privacy],
    "POST /v1/studio/conversations": [start_conversation],
    "POST /v1/studio/conversations/{conversation_id}/files": [attach_file],
    "POST /v1/studio/conversations/{conversation_id}/messages": [send_message],
    "POST /v1/studio/conversations/{conversation_id}/retry": [retry_reply],
    "POST /v1/studio/brands/{brand_id}/accept-concept": [accept_concept, accept_again],
    "POST /v1/studio/brands/{brand_id}/images/{image_id}/retry": [retry_image],
    "POST /v1/studio/brands/{brand_id}/logo": [choose_logo],
    "POST /v1/studio/brands/{brand_id}/confirm": [confirm_brand, confirm_again],
}


@pytest.mark.parametrize("prepare", [one for several in ACTIONS.values() for one in several])
async def test_it_counts_as_activity(
    app: FastAPI, client: httpx.AsyncClient, clock: FixedClock, prepare: Prepare
) -> None:
    ana = await new_creator(client)
    act = await prepare(app, client, ana)
    later = clock.now() + timedelta(days=300)
    app.state.clock = FixedClock(later)
    assert (await act()).is_success

    creator_id = UUID(ana["X-Dev-Creator-Id"])
    async with context_opener(app.state)() as ctx:
        creator = (await partners.get_creators(ctx, [creator_id]))[creator_id]
    assert creator.last_activity_at == later


def test_no_action_is_left_out(app: FastAPI) -> None:
    """If this fails, there is a new creator request: add it above."""
    changes = {
        f"{method.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if path.startswith("/v1/studio") and method != "get"
    }
    assert changes == set(ACTIONS)
