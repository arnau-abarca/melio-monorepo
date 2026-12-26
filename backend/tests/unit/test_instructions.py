"""The agent's written instructions (tasks 2.10 and 3.13)."""

import pytest

from melio.modules.ai.prompts import CURRENT_VERSION, load_instructions


def test_loads_the_text_and_its_version() -> None:
    instructions = load_instructions()
    assert instructions.version == CURRENT_VERSION == "brand_builder_v4"
    assert instructions.text.startswith("You are the brand builder of Melio Studio.")


@pytest.mark.parametrize(
    "rule",
    [
        "You build the brand together with the creator, one topic at a time",
        "Never hand them a finished brand after one or two messages",
        "End with one question about one thing",
        "what kind of food they would like to offer",
        "Start with the star dish",
        "sum up the concept in a few sentences and ask whether it is what they have in mind",
        "a brand or a place whose style they love",
        "Save before you reply",
        "exactly as the creator names it",
        "4 to 8 dishes",
        "Save every ingredient, those of sauces and sides included",
        "any that people would not expect in that dish",
        "Indicative prices, VAT included",
        "Precios orientativos, IVA incluido",
        "Preus orientatius, IVA inclòs",
        "how much they would like to earn per dish sold",
        "Never suggest an amount",
        "higher than the price of a dish",
        "dishes with their own amount keep it",
        "Never name businesses with the same or a similar name",
        "legally available",
        "Never copy or save its name, logo or slogans",
        "printed stickers, sleeves or stamps on standard containers",
        "two quick questions about their audience",
        "say that they only need to confirm it",
        "Spanish, Catalan or English",
        "Do not open with praise",
        "Never write notes to yourself",
        "Never invent or exaggerate facts",
        "Never promise a launch",
        "free of allergens or suitable for a diet or an allergy",
        "hateful or illegal",
        "Never ask about equipment, how many followers they have or in which city",
        "Never ask for the creator's name, email, phone number, address or social media accounts",
        "Each conversation builds one brand",
    ],
)
def test_covers_the_rules_in_the_spec(rule: str) -> None:
    assert rule in load_instructions().text


def test_earlier_versions_are_kept() -> None:
    texts = {load_instructions(f"brand_builder_v{n}").text for n in (1, 2, 3, 4)}
    assert len(texts) == 4


def test_an_unknown_version_fails() -> None:
    with pytest.raises(FileNotFoundError):
        load_instructions("brand_builder_v0")


def test_they_stay_short() -> None:
    """The founder asked for few rules, so that the agent talks naturally (task 3.22)."""
    assert len(load_instructions().text.split()) < 1500
