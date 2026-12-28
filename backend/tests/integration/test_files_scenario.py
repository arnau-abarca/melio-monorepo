"""Files and recipes in one conversation, from beginning to end (task 4.13)."""

import httpx

from melio.modules.ai import CreatorMessage
from tests.files import pdf, word
from tests.integration.test_recipe_action import Kitchen, kitchen
from tests.integration.test_studio_files import attach

__all__ = ["kitchen"]  # the fixture

RECIPE = (
    "Tortilla de la tía Àngels\n- 6 huevos\n- 1 kg de patatas, ni una más!!\nFreír a fuego lento."
)


async def test_files_and_recipes_in_a_conversation(
    kitchen: Kitchen, client: httpx.AsyncClient
) -> None:
    # Files that are refused leave no trace in the conversation.
    for content, name, code in (
        (b"PK\x03\x04 a zip", "recipes.zip", "file_type_not_accepted"),
        (b"a" * (10 * 1024 * 1024 + 1), "recipe.txt", "file_too_large"),
    ):
        refused = await attach(client, kitchen.creator, kitchen.url, content, name)
        assert (refused.status_code, refused.json()["code"]) == (422, code)

    # A PDF recipe becomes a dish of the menu, with its original text.
    file_id = await kitchen.attach(pdf(RECIPE), "tortilla.pdf")
    results = await kitchen.say(
        "This is my aunt's recipe",
        ("save_brand_draft", {"add_dishes": [{"name": "Tortilla", "price": 8}]}),
        (
            "save_recipe",
            {"name": "Tortilla", "source": "file", "file_number": 1, "dish": "Tortilla"},
        ),
    )
    assert [result["saved"] for result in results] == [True, True]
    brand = await kitchen.brand()
    [recipe] = brand["recipes"]
    [dish] = [dish for dish in brand["dishes"] if dish["id"] == recipe["dish_id"]]
    assert dish["name"] == "Tortilla"
    assert (recipe["original_text"], recipe["source_file_id"]) == (RECIPE, file_id)

    # The agent is told about a damaged file, cannot use it, and the conversation goes on.
    await kitchen.attach(word("Bravas")[:-300], "bravas.docx")
    [result] = await kitchen.say(
        "And this is another one",
        ("save_recipe", {"name": "Bravas", "source": "file", "file_number": 2}),
    )
    assert (result["saved"], result["code"]) == (False, "file_not_readable")
    request = kitchen.app.state.llm.requests[-1]
    [*_, message] = [item for item in request.history if isinstance(item, CreatorMessage)]
    [damaged] = message.files
    assert request.files[damaged].content is None
    assert "cannot be read, because it is damaged" in request.files[damaged].label
    await kitchen.say(
        "Never mind, call it Tortilla Àngels", ("save_brand_draft", {"name": "Àngels"})
    )
    after = await kitchen.brand()
    assert (after["identity"]["name"], after["recipes"]) == ("Àngels", [recipe])
