"""Creators attach and download their files (task 4.5)."""

from pathlib import Path
from typing import Any
from uuid import uuid7

import httpx
import pytest
from fastapi import FastAPI

from melio.infra.context import context_opener
from melio.integrations.storage.local import LocalFileStorage
from melio.modules.files import check_upload, store_upload
from tests.files import image, pdf, word
from tests.integration.test_studio_conversations import CONVERSATIONS, new_creator

FILES = "/v1/studio/files"


async def attach(
    client: httpx.AsyncClient,
    creator: dict[str, str],
    url: str,
    content: bytes,
    name: str = "recipe.pdf",
    rights: str | None = "true",
) -> httpx.Response:
    return await client.post(
        f"{url}/files",
        headers=creator,
        files={"file": (name, content)},
        data={"rights_confirmed": rights} if rights is not None else {},
    )


@pytest.fixture
async def ana(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_creator(client)


@pytest.fixture
async def url(client: httpx.AsyncClient, ana: dict[str, str]) -> str:
    started = (await client.post(CONVERSATIONS, headers=ana)).json()
    return f"{CONVERSATIONS}/{started['id']}"


@pytest.mark.parametrize(
    ("content", "name", "kind", "media_type"),
    [
        (pdf("Croquetas"), "receta de la àvia.pdf", "pdf", "application/pdf"),
        (image(), "logo.png", "png", "image/png"),
        (b"<script>alert(1)</script>", "page.html", "txt", "text/plain; charset=utf-8"),
    ],
)
async def test_attach_and_download(
    client: httpx.AsyncClient,
    ana: dict[str, str],
    url: str,
    content: bytes,
    name: str,
    kind: str,
    media_type: str,
) -> None:
    response = await attach(client, ana, url, content, name)
    assert response.status_code == 201
    file = response.json()
    assert (file["name"], file["type"], file["size"]) == (name, kind, len(content))
    assert (file["can_be_read"], file["problem"]) == (True, None)

    downloaded = await client.get(f"{FILES}/{file['id']}", headers=ana)
    assert (downloaded.status_code, downloaded.content) == (200, content)
    assert downloaded.headers["content-type"] == media_type
    assert downloaded.headers["content-disposition"].startswith("attachment; filename*=UTF-8''")
    assert downloaded.headers["x-content-type-options"] == "nosniff"


async def test_a_damaged_file_is_kept_and_marked(
    client: httpx.AsyncClient, ana: dict[str, str], url: str
) -> None:
    broken = word("Croquetas")[:-300]
    response = await attach(client, ana, url, broken, "recipe.docx")
    assert response.status_code == 201
    file = response.json()
    assert (file["can_be_read"], file["problem"]) == (False, "damaged")
    assert (await client.get(f"{FILES}/{file['id']}", headers=ana)).content == broken


async def test_another_creators_files(
    client: httpx.AsyncClient, ana: dict[str, str], url: str, tmp_path: Path
) -> None:
    file = (await attach(client, ana, url, b"Mine", "a.txt")).json()
    eva = await new_creator(client, "eva")
    for file_id in (file["id"], uuid7()):
        response = await client.get(f"{FILES}/{file_id}", headers=eva)
        assert (response.status_code, response.json()["code"]) == (404, "file_not_found")
    response = await attach(client, eva, url, b"Not mine", "a.txt")
    assert (response.status_code, response.json()["code"]) == (404, "conversation_not_found")
    assert len(list((tmp_path / "files").iterdir())) == 1


@pytest.mark.parametrize(
    ("content", "rights", "status", "code"),
    [
        (b"MZ\x90\x00", "true", 422, "file_type_not_accepted"),
        (b"a" * (11 * 1024 * 1024), "true", 422, "file_too_large"),
        (b"", "true", 422, "file_empty"),
        (b"Hola", "false", 422, "rights_not_confirmed"),
        (b"Hola", None, 422, "invalid_request"),
    ],
)
async def test_refused_files_are_not_kept(
    client: httpx.AsyncClient,
    ana: dict[str, str],
    url: str,
    tmp_path: Path,
    content: bytes,
    rights: str | None,
    status: int,
    code: str,
) -> None:
    response = await attach(client, ana, url, content, "recipe.pdf", rights)
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert not (tmp_path / "files").exists()


async def test_nothing_is_left_behind_if_the_copy_cannot_be_stored(
    app: FastAPI, storage: LocalFileStorage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upload = check_upload("photo.png", image(), rights_confirmed=True)
    save = storage.save

    async def full_disk(content: bytes) -> str:
        if content != upload.content:
            raise OSError("No space left")
        return await save(content)

    monkeypatch.setattr(storage, "save", full_disk)
    with pytest.raises(OSError, match="No space left"):
        await store_upload(context_opener(app.state), storage, upload)
    assert list((tmp_path / "files").iterdir()) == []


async def test_the_eleventh_file(
    client: httpx.AsyncClient, ana: dict[str, str], url: str, tmp_path: Path
) -> None:
    for number in range(10):
        assert (await attach(client, ana, url, f"{number}".encode())).status_code == 201
    response = await attach(client, ana, url, image())
    error: dict[str, Any] = response.json()
    assert (response.status_code, error["code"]) == (409, "too_many_files")
    # Neither the file nor its smaller copy is left behind.
    assert len(list((tmp_path / "files").iterdir())) == 10
