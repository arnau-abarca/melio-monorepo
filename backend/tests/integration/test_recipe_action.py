"""The agent saves the creator's recipes word for word (tasks 4.9 and 4.10)."""

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from melio.integrations.llm.fake import PreparedReply
from melio.modules.ai import ActionResults
from tests.files import image, pdf, word
from tests.integration.test_hq_brands import BRANDS as HQ_BRANDS
from tests.integration.test_studio_brands import get
from tests.integration.test_studio_conversations import CONVERSATIONS, HQ, new_creator
from tests.integration.test_studio_files import attach

RECIPE = "Croquetas de la àvia\r\n\r\n1  l de leche\n100 g de harina\n  Freír en aceite."
MENU = {"add_dishes": [{"name": "Croquetas", "price": 9}, {"name": "Bravas", "price": 7}]}


class Kitchen:
    """A creator with two dishes on the menu."""

    def __init__(self, app: FastAPI, client: httpx.AsyncClient) -> None:
        self.app, self.client = app, client

    async def open(self) -> None:
        self.creator = await new_creator(self.client)
        started = (await self.client.post(CONVERSATIONS, headers=self.creator)).json()
        self.url = f"{CONVERSATIONS}/{started['id']}"
        self.brand_id = started["brand"]["id"]
        await self.say("Croquetas and bravas", ("save_brand_draft", MENU))

    async def say(self, text: str, *actions: tuple[str, dict[str, Any]]) -> list[Any]:
        """The creator writes and the agent does this. Returns what it is told."""
        llm = self.app.state.llm
        llm.prepare(PreparedReply(actions=actions), PreparedReply(text="Done!"))
        response = await self.client.post(
            f"{self.url}/messages", headers=self.creator, json={"text": text}
        )
        assert "event: done" in response.text
        results = llm.requests[-1].history[-1]
        assert isinstance(results, ActionResults)
        return [json.loads(result.content) for result in results.results]

    async def attach(self, content: bytes, name: str) -> str:
        file = (await attach(self.client, self.creator, self.url, content, name)).json()
        return str(file["id"])

    async def brand(self) -> Any:
        return await get(self.client, self.creator, self.brand_id)


@pytest.fixture
async def kitchen(app: FastAPI, client: httpx.AsyncClient) -> Kitchen:
    kitchen = Kitchen(app, client)
    await kitchen.open()
    return kitchen


def save(**given: Any) -> tuple[str, dict[str, Any]]:
    return "save_recipe", {"name": "Croquetas de la àvia"} | given


async def test_a_recipe_in_a_message(kitchen: Kitchen) -> None:
    [result] = await kitchen.say(RECIPE, save(source="message", dish="Croquetas"))
    assert result["saved"] is True
    assert result["recipes"] == [
        {"name": "Croquetas de la àvia", "dish": "Croquetas", "has_adapted_version": False}
    ]
    brand = await kitchen.brand()
    [recipe] = brand["recipes"]
    assert recipe["original_text"] == RECIPE  # word for word, spaces and line breaks included
    assert (recipe["is_transcription"], recipe["adapted_text"]) == (False, None)
    assert recipe["dish_id"] == brand["dishes"][0]["id"]
    assert (recipe["source_file_id"], recipe["source_message_id"] is not None) == (None, True)


async def test_a_recipe_in_an_earlier_message_with_other_things(kitchen: Kitchen) -> None:
    await kitchen.say(f"Look at this!\n{RECIPE}\nWhat do you think?", ("save_brand_draft", {}))
    marks = {"starts_with": "croquetas de la àvia 1 l", "ends_with": "Freír en aceite."}
    [result] = await kitchen.say("Yes, save it", save(source="message", **marks))
    assert result["saved"] is True
    [recipe] = (await kitchen.brand())["recipes"]
    assert recipe["original_text"] == RECIPE


@pytest.mark.parametrize(
    ("content", "name"),
    [
        (RECIPE.encode(), "recipe.txt"),
        (word("Croquetas", "1 l de leche"), "recipe.docx"),
        (pdf("Croquetas\n1 l de leche"), "recipe.pdf"),
    ],
)
async def test_a_recipe_in_a_file(kitchen: Kitchen, content: bytes, name: str) -> None:
    await kitchen.attach(b"Something else", "other.txt")
    file_id = await kitchen.attach(content, name)
    await kitchen.say("My recipe", save(source="file", file_number=2, dish="Croquetas"))
    [recipe] = (await kitchen.brand())["recipes"]
    expected = RECIPE if name.endswith("txt") else "Croquetas\n1 l de leche"
    assert recipe["original_text"] == expected
    assert (recipe["source_file_id"], recipe["source_message_id"]) == (file_id, None)
    assert recipe["is_transcription"] is False


@pytest.mark.parametrize("content", [image(), pdf("")])
async def test_a_photo_of_a_recipe_is_copied_by_the_agent(kitchen: Kitchen, content: bytes) -> None:
    await kitchen.attach(content, "photo")
    given = {"source": "file", "file_number": 1}
    [refused, saved] = await kitchen.say(
        "My recipe", save(**given), save(**given, transcription="1 l de leche")
    )
    assert refused["code"] == "transcription_needed"
    assert saved["saved"] is True
    [recipe] = (await kitchen.brand())["recipes"]
    assert (recipe["original_text"], recipe["is_transcription"]) == ("1 l de leche", True)


async def test_a_scanned_pdf_with_a_little_text_is_copied_too(kitchen: Kitchen) -> None:
    await kitchen.attach(pdf("Scanned with CamScanner", "Scanned with CamScanner"), "scan.pdf")
    words = "Croquetas de la àvia: 1 l de leche y 100 g de harina"
    given = {"source": "file", "file_number": 1, "transcription": words}
    [saved] = await kitchen.say("My recipe", save(**given))
    assert saved["saved"] is True
    [recipe] = (await kitchen.brand())["recipes"]
    assert (recipe["original_text"], recipe["is_transcription"]) == (words, True)


async def test_the_text_of_a_pdf_is_used_instead_of_a_copy(kitchen: Kitchen) -> None:
    await kitchen.attach(pdf("Croquetas de la àvia: 1 l de leche"), "recipe.pdf")
    given = {"source": "file", "file_number": 1, "transcription": "Croquettes: 1 l of milk"}
    [refused] = await kitchen.say("My recipe", save(**given))
    assert refused["code"] == "transcription_not_needed"


async def test_a_recipe_that_may_be_cut_is_not_saved(kitchen: Kitchen) -> None:
    text = "x " * 24_980 + "Croquetas: 1 l de leche. " + "Freír. " * 10
    await kitchen.attach(text.encode(), "book.txt")
    given = {"source": "file", "file_number": 1, "starts_with": "Croquetas:"}
    [refused, saved] = await kitchen.say(
        "My recipe", save(**given), save(**given, ends_with="de leche.")
    )
    assert refused["code"] == "recipe_may_be_cut"
    assert saved["saved"] is True
    [recipe] = (await kitchen.brand())["recipes"]
    assert recipe["original_text"] == "Croquetas: 1 l de leche."


async def test_many_recipes_can_be_saved_one_by_one(kitchen: Kitchen) -> None:
    llm = kitchen.app.state.llm
    names = [f"Recipe {number}" for number in range(1, 9)]
    steps = [PreparedReply(actions=(save(name=name, source="message"),)) for name in names]
    llm.prepare(*steps, PreparedReply(text="Done!"))
    response = await kitchen.client.post(
        f"{kitchen.url}/messages", headers=kitchen.creator, json={"text": RECIPE}
    )
    assert "event: done" in response.text
    assert [recipe["name"] for recipe in (await kitchen.brand())["recipes"]] == names


async def test_the_original_never_changes(kitchen: Kitchen) -> None:
    await kitchen.say(RECIPE, save(source="message"))
    [adapted, other] = await kitchen.say(
        "Make it travel better",
        save(adapted_text="Bake them.", dish="Croquetas"),
        save(source="message"),
    )
    assert adapted["recipes"][0]["has_adapted_version"] is True
    assert (other["saved"], other["code"]) == (False, "recipe_already_saved")
    [recipe] = (await kitchen.brand())["recipes"]
    assert (recipe["original_text"], recipe["adapted_text"]) == (RECIPE, "Bake them.")


@pytest.mark.parametrize(
    ("given", "code"),
    [
        ({}, "recipe_not_found"),  # new, but without saying where it is
        ({"source": "file"}, "invalid_input"),
        ({"source": "message", "file_number": 1}, "invalid_input"),
        ({"source": "message", "transcription": "x"}, "invalid_input"),
        ({"source": "message", "starts_with": " "}, "invalid_input"),
        ({"source": "message", "original_text": "invented"}, "invalid_input"),
        ({"source": "message", "starts_with": "Not there"}, "recipe_text_not_found"),
        ({"source": "message", "dish": "Paella"}, "dish_not_found"),
        ({"source": "file", "file_number": 3}, "file_not_found"),
        ({"source": "file", "file_number": 0}, "file_not_found"),
        ({"source": "file", "file_number": 2}, "file_not_readable"),
        ({"source": "file", "file_number": 1, "transcription": "x"}, "transcription_not_needed"),
        ({"source": "file", "file_number": 1, "ends_with": "Not there"}, "recipe_text_not_found"),
    ],
)
async def test_a_mistake_is_explained_and_saves_nothing(
    kitchen: Kitchen, given: dict[str, Any], code: str
) -> None:
    await kitchen.attach(RECIPE.encode(), "recipe.txt")
    await kitchen.attach(b"%PDF-1.4", "broken.pdf")
    [result] = await kitchen.say("My recipe", save(**given))
    assert (result["saved"], result["code"]) == (False, code)
    assert (await kitchen.brand())["recipes"] == []


async def test_recipes_are_in_the_versions_and_in_hq(kitchen: Kitchen) -> None:
    await kitchen.say(RECIPE, save(source="message", dish="Croquetas"))
    with_recipe = await kitchen.brand()
    # The dish goes, but the recipe stays. The earlier version is still as it was.
    await kitchen.say("No croquetas", ("save_brand_draft", {"remove_dishes": ["Croquetas"]}))
    now = await kitchen.brand()
    assert (with_recipe["version"], now["version"]) == (2, 3)
    [recipe] = now["recipes"]
    assert recipe == with_recipe["recipes"][0] | {"dish_id": None}

    path = f"{kitchen.brand_id}/versions"
    versions = (await get(kitchen.client, kitchen.creator, path))["items"]
    assert [v["brand"]["recipes"] for v in versions] == [
        now["recipes"], with_recipe["recipes"], [],
    ]  # fmt: skip
    in_hq = (await kitchen.client.get(f"{HQ_BRANDS}/{kitchen.brand_id}", headers=HQ)).json()
    assert (in_hq["recipes"], in_hq["versions"]) == (now["recipes"], versions)


async def test_the_agent_remembers_the_recipes_without_their_text(kitchen: Kitchen) -> None:
    await kitchen.say(RECIPE, save(source="message", dish="Croquetas"))
    kitchen.app.state.llm.prepare(PreparedReply(text="Hi"))
    await kitchen.client.post(
        f"{kitchen.url}/messages", headers=kitchen.creator, json={"text": "Hi"}
    )
    note = kitchen.app.state.llm.requests[-1].history[-1].text
    assert json.loads(note.split("\n", 1)[1])["recipes"] == [
        {"name": "Croquetas de la àvia", "dish": "Croquetas", "has_adapted_version": False}
    ]
    assert "harina" not in note
