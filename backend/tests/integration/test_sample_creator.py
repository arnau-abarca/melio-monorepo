"""The sample creator command (task 1.24)."""

import asyncio

import httpx
import pytest

from melio.dev import create_sample_creator
from melio.infra.settings import Settings


async def test_the_id_works_in_the_profile_request(
    settings: Settings, client: httpx.AsyncClient
) -> None:
    first = await asyncio.to_thread(create_sample_creator, settings)
    second = await asyncio.to_thread(create_sample_creator, settings)
    assert first != second
    response = await client.get("/v1/studio/profile", headers={"X-Dev-Creator-Id": str(first)})
    assert response.status_code == 200
    assert response.json()["name"] == "Sample Creator"
    listed = await client.get("/v1/hq/creators", headers={"X-Dev-HQ-User": "marta"})
    assert [item["is_internal_tester"] for item in listed.json()["items"]] == [True, True]


def test_refuses_in_production(settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="login stand-in"):
        create_sample_creator(settings.model_copy(update={"environment": "production"}))
