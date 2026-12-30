"""Security rules that every request must follow, also the ones added later (task 7.10)."""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.files import image
from tests.integration.test_accept_concept import accept
from tests.integration.test_choose_logo import choose
from tests.integration.test_confirm_brand import ready_to_confirm
from tests.integration.test_delete_creator import everything
from tests.integration.test_hq_brands import start
from tests.integration.test_studio_brands import get
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import attach

type Requests = list[tuple[str, str]]


def requests(app: FastAPI, section: str) -> Requests:
    return [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if path.startswith(f"/v1/{section}/")
    ]


async def test_nobody_enters_without_saying_who_they_are(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """And a creator cannot use the requests of HQ, or the other way round."""
    ana = await new_creator(client)
    checked = 0
    for section, wrong in (("studio", HQ), ("hq", ana)):
        for method, path in requests(app, section):
            for headers in ({}, wrong):
                response = await client.request(method, path, headers=headers)
                assert response.status_code == 401, (method, path)
                checked += 1
    assert checked > 40  # the search works


# What a request needs to be valid, so that it is refused only for whose it is.
BODIES: dict[str, dict[str, Any]] = {
    "/v1/studio/conversations/{conversation_id}/messages": {"json": {"text": "Hola"}},
    "/v1/studio/conversations/{conversation_id}/files": {
        "files": {"file": ("a.png", image())},
        "data": {"rights_confirmed": "true"},
    },
}


async def test_nobody_reaches_what_belongs_to_another_creator(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """The answer is "not found", so they do not even learn that it exists."""
    ana, eva = await new_creator(client, "ana"), await new_creator(client, "eva")
    conversation = await ready_to_confirm(app, client, ana)
    brand_id = conversation["brand"]["id"]
    assert (await accept(client, ana, brand_id)).is_success
    brand = await get(client, ana, brand_id)
    ids = {
        "conversation_id": conversation["id"],
        "brand_id": brand_id,
        "image_id": brand["images"][0]["id"],
        "file_id": brand["logo_file_id"],
    }
    before = await everything(app.state.database)

    hers = [(method, path) for method, path in requests(app, "studio") if "{" in path]
    for method, path in hers:
        body = BODIES.get(path, {"json": {"file_id": ids["file_id"]}} if "/logo" in path else {})
        response = await client.request(method, path.format(**ids), headers=eva, **body)
        assert response.status_code == 404, (method, path, response.text)
    assert len(hers) >= 11
    assert await everything(app.state.database) == before


@pytest.mark.parametrize(
    "content",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b"<!DOCTYPE html><script>alert(1)</script>",
    ],
)
async def test_a_drawing_or_page_with_a_program_inside_is_only_text(
    client: httpx.AsyncClient, content: bytes
) -> None:
    """Whatever its name, a browser never runs it and it cannot be the logo."""
    ana = await new_creator(client)
    conversation = await start(client, ana)
    url = f"{CONVERSATIONS}/{conversation['id']}"
    attached = await attach(client, ana, url, content, "logo.svg")
    assert (attached.status_code, attached.json()["type"]) == (201, "txt")
    file_id = attached.json()["id"]
    refused = await choose(client, ana, conversation, file_id)
    assert (refused.status_code, refused.json()["code"]) == (409, "logo_not_an_image")

    for link, who in ((f"/v1/studio/files/{file_id}", ana), (f"/v1/hq/files/{file_id}", HQ)):
        downloaded = await client.get(link, headers=who)
        assert downloaded.headers["content-type"].startswith("text/plain")
        assert downloaded.headers["content-disposition"].startswith("attachment")
        assert downloaded.headers["x-content-type-options"] == "nosniff"
