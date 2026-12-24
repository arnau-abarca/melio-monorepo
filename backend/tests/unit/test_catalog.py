"""Fixed lists of cuisines, food formats and equipment (task 2.1)."""

import re
from enum import StrEnum

import pytest

from melio.infra.settings import BACKEND_DIR
from melio.kernel.errors import ValidationFailedError
from melio.modules.brands.domain.catalog import Cuisine, Equipment, FoodFormat, choose

LISTS: list[tuple[type[StrEnum], str, int]] = [
    (Cuisine, "Cuisine", 16),
    (FoodFormat, "Food format", 15),
    (Equipment, "Equipment", 12),
]
SPEC = BACKEND_DIR.parent / "specs" / "001-backend-ai-brand-builder" / "spec.md"


@pytest.mark.parametrize(("options", "title", "size"), LISTS)
def test_the_lists_are_the_ones_in_the_spec(options: type[StrEnum], title: str, size: int) -> None:
    line = re.search(rf"^- \*\*{title}:\*\* (.+)$", SPEC.read_text(encoding="utf-8"), re.M)
    assert line is not None
    assert [option.value for option in options] == line[1].split(", ")
    assert len(options) == size


@pytest.mark.parametrize("options", [Cuisine, FoodFormat, Equipment])
def test_every_listed_value_is_accepted(options: type[StrEnum]) -> None:
    for option in options:
        description = "Peruvian" if option.value == "other" else None
        assert choose(options, option.value, description).value is option


@pytest.mark.parametrize("options", [Cuisine, FoodFormat, Equipment])
@pytest.mark.parametrize("value", ["Klingon", "", "OTHER"])
def test_unlisted_values_are_rejected(options: type[StrEnum], value: str) -> None:
    with pytest.raises(ValidationFailedError) as error:
        choose(options, value)
    assert error.value.code == "not_in_list"
    assert "other" in error.value.details["allowed"]


@pytest.mark.parametrize("description", [None, "", "   "])
def test_other_needs_a_description(description: str | None) -> None:
    with pytest.raises(ValidationFailedError) as error:
        choose(Cuisine, "other", description)
    assert error.value.code == "description_required"


def test_descriptions_are_tidied_short_and_only_for_other() -> None:
    assert (
        choose(Cuisine, "other", "  Peruvian  street food ").description == "Peruvian street food"
    )
    with pytest.raises(ValidationFailedError):
        choose(Cuisine, "other", "x" * 101)
    with pytest.raises(ValidationFailedError):
        choose(Cuisine, "Greek", "from the islands")
