"""The agent's written instructions (task 2.10)."""

import pytest

from melio.modules.ai.prompts import CURRENT_VERSION, load_instructions


def test_loads_the_text_and_its_version() -> None:
    instructions = load_instructions()
    assert instructions.version == CURRENT_VERSION == "brand_builder_v1"
    assert instructions.text.startswith("You are the brand builder of Melio Studio.")


@pytest.mark.parametrize(
    "rule",
    [
        "what kind of food they would like to offer",
        "at most four in the whole conversation, counting the city",
        "Spanish, Catalan or English",
        "before you write your reply",
        "Never promise a launch",
        "legally available",
        "free of allergens",
        "hateful or illegal",
        "Never ask for the creator's name, email, phone number, address or social media accounts",
        "exactly as the creator names it",
    ],
)
def test_covers_the_rules_in_the_spec(rule: str) -> None:
    assert rule in load_instructions().text


def test_an_unknown_version_fails() -> None:
    with pytest.raises(FileNotFoundError):
        load_instructions("brand_builder_v0")
