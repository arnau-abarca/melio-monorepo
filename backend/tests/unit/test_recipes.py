"""The creator's recipes (task 4.8, FR-14)."""

from dataclasses import FrozenInstanceError
from uuid import uuid7

import pytest

from melio.kernel.errors import ConflictError, NotFoundError, ValidationFailedError
from melio.modules.brands.domain.brand import BrandStatus
from melio.modules.brands.domain.recipe import (
    MAX_RECIPE_LENGTH,
    MAX_RECIPES,
    Recipe,
    RecipeSource,
    excerpt,
)
from tests.unit.test_brand import make as new_brand
from tests.unit.test_menu import new_dish

TEXT = "  Croquetas\r\n\r\n- 1 l de leche\n"


def recipe(name: str = "Croquetas", text: str = TEXT) -> Recipe:
    return Recipe(
        id=uuid7(), name=name, original_text=text, source=RecipeSource(message_id=uuid7())
    )


def test_the_adapted_version_leaves_the_original_unchanged() -> None:
    brand, dish, original = new_brand(), new_dish("Croquetas de la àvia"), recipe()
    brand.add_dish(dish)
    brand.add_recipe(original)
    assert brand.recipes[0].original_text == TEXT  # not even tidied

    brand.change_recipe(original.id, adapted_text="With oat milk", dish_id=dish.id)
    [changed] = brand.recipes
    assert (changed.adapted_text, changed.dish_id) == ("With oat milk", dish.id)
    brand.change_recipe(original.id, adapted_text="With soy milk")
    [changed] = brand.recipes
    assert (changed.adapted_text, changed.dish_id) == ("With soy milk", dish.id)
    assert (changed.original_text, changed.source) == (TEXT, original.source)
    with pytest.raises(FrozenInstanceError):
        changed.original_text = "Mine now"  # type: ignore[misc]


def test_a_recipe_outlives_its_dish() -> None:
    brand, dish = new_brand(), new_dish()
    brand.add_dish(dish)
    brand.add_recipe(recipe())
    brand.change_recipe(brand.recipes[0].id, dish_id=dish.id)
    brand.remove_dish(dish.id)
    assert (brand.recipes[0].dish_id, brand.recipes[0].original_text) == (None, TEXT)


def test_what_is_refused() -> None:
    brand = new_brand()
    brand.add_recipe(recipe())
    with pytest.raises(ValidationFailedError, match="already a recipe"):
        brand.add_recipe(recipe("  CROQUETAS "))
    with pytest.raises(NotFoundError):
        brand.change_recipe(brand.recipes[0].id, dish_id=uuid7())
    with pytest.raises(NotFoundError):
        brand.change_recipe(uuid7(), adapted_text="x")
    for text in (" \n", "a" * (MAX_RECIPE_LENGTH + 1)):
        with pytest.raises(ValidationFailedError):
            recipe(text=text)
    for ids in ({}, {"message_id": uuid7(), "file_id": uuid7()}):
        with pytest.raises(ValueError, match="either"):
            RecipeSource(**ids)
    for number in range(1, MAX_RECIPES):
        brand.add_recipe(recipe(f"Recipe {number}"))
    with pytest.raises(ValidationFailedError, match="at most"):
        brand.add_recipe(recipe("One more"))
    brand.status = BrandStatus.CONFIRMED
    with pytest.raises(ConflictError):
        brand.change_recipe(brand.recipes[0].id, adapted_text="x")


def test_words_that_are_repeated_do_not_mark_a_recipe() -> None:
    source = "Index: Croquetas\n\nCroquetas\nFreír bien.\nReposar.\nFreír bien. Listo"
    with pytest.raises(ValidationFailedError, match="more than once"):
        excerpt(source, starts_with="Croquetas", ends_with=None)
    with pytest.raises(ValidationFailedError, match="more than once"):
        excerpt(source, starts_with="Croquetas Freír", ends_with="Freír bien.")
    found = excerpt(source, starts_with="Croquetas Freír", ends_with="Reposar. Freír bien.")
    assert found == "Croquetas\nFreír bien.\nReposar.\nFreír bien."


def test_words_of_a_pdf_are_found_although_they_are_written_differently() -> None:
    # One character for "fi", a curved apostrophe and an accent that is a character of its own.
    source = "1. Patatas con\ufb01tadas amb l\u2019oli\n2. Jamo\u0301n y cafe\u0301\n3. Fin"
    found = excerpt(source, starts_with="Patatas confitadas", ends_with="amb l'oli")
    assert found == "Patatas con\ufb01tadas amb l\u2019oli"
    found = excerpt(source, starts_with="Jamón", ends_with="y café")
    assert found == "Jamo\u0301n y cafe\u0301"


SOURCE = "Hola! Esta es la receta:\n\nCroquetas (4 pers.)\n1  l de leche\nFreír. ¡Listo!\nGracias"


@pytest.mark.parametrize(
    ("starts_with", "ends_with", "expected"),
    [
        (None, None, SOURCE),
        (
            "Croquetas (4 pers.) 1 l",
            "¡Listo!",
            "Croquetas (4 pers.)\n1  l de leche\nFreír. ¡Listo!",
        ),
        ("croquetas", None, "Croquetas (4 pers.)\n1  l de leche\nFreír. ¡Listo!\nGracias"),
        (None, "receta:", "Hola! Esta es la receta:"),
        ("Croquetas", "Croquetas (4 pers.)", "Croquetas (4 pers.)"),
        ("Croquetas de jamón", None, None),
        ("Croquetas", "Hola!", None),  # it is before the start
        (".*", None, None),
        ("CROQUETAS", "Freir. ¡Listo!", "Croquetas (4 pers.)\n1  l de leche\nFreír. ¡Listo!"),
    ],
)
def test_the_part_with_the_recipe(
    starts_with: str | None, ends_with: str | None, expected: str | None
) -> None:
    assert excerpt(SOURCE, starts_with=starts_with, ends_with=ends_with) == expected
