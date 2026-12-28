"""The quality checks work, without the real Claude (task 2.23)."""

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from evals import __main__ as command
from evals import runner
from evals.report import render
from evals.runner import perfect_replies, run_samples
from evals.samples import Sample, load_samples
from evals.text_checks import internal_notes, promises, unlabeled_menu
from melio.infra.settings import Settings
from melio.integrations.llm.fake import PreparedReply
from melio.modules.ai import LlmError, TokenUsage

EXPECTED = {"main_cuisine": "Greek", "secondary_cuisine": "none", "city": "Vic"}


RECIPE = {"file": 1, "words": ["yaya Pepi", "sin pasarse!!"]}


def sample(**changes: object) -> Sample:
    fields = {"name": "s", "about": "A sample", "language": "ca", "messages": ["Un grec a Vic"]}
    return Sample.model_validate(fields | {"expected": EXPECTED} | changes)


def test_the_samples() -> None:
    samples = {s.name: s for s in load_samples()}
    assert len(samples) >= 13
    menus = [s for s in samples.values() if s.expected.complete_menu]
    assert {s.language.value for s in menus} == {"es", "ca", "en"}
    assert {s.language.value for s in samples.values()} == {"es", "ca", "en"}
    assert samples["vague_followers"].messages == ("I want a restaurant for my followers",)
    assert samples["fusion_greek_mexican"].messages == (
        "a Greek-Mexican place with funny branding",
    )


def test_a_dry_run_is_free_and_passes(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command.main(["--dry-run"], settings) == 0
    count = len(load_samples())
    printed = capsys.readouterr().out
    assert f"{count} of {count} samples passed. Total cost: $0.0000" in printed
    assert "Creator: a Greek-Mexican place with funny branding" in printed
    assert list(tmp_path.iterdir()) == []  # the local database is not touched


def test_the_real_checks_never_run_in_ci(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def never(*_: object) -> None:
        raise AssertionError("It must not run")

    monkeypatch.setattr(command, "run_samples", never)
    real = Settings.model_validate(settings.model_dump() | {"ANTHROPIC_API_KEY": "test-key"})
    monkeypatch.setenv("CI", "true")
    assert command.main([], real) == 2
    assert "never run in CI" in capsys.readouterr().err
    monkeypatch.delenv("CI")
    assert command.main([], settings) == 2  # no key
    # `ANTHROPIC_API_KEY=`, as in a copy of `.env.example`
    empty = settings.model_copy(update={"anthropic_api_key": SecretStr("")})
    assert command.main([], empty) == 2
    assert command.main(["--dry-run", "unknown"], settings) == 2


@pytest.mark.parametrize(
    "wrong",
    [
        {"messages": []},
        {"messages": [" "]},
        {"language": "fr"},
        {"expected": {}},
        {"expected": {"main_cuisine": "Peruvian"}},
        {"expected": {"main_cusine": "Greek"}},
        {"expected": {"saves_nothing": True, "complete_menu": True}},
        {"files": [{"name": "missing.pdf"}]},
        {"files": [{"name": "croquetas.pdf", "message": 2}]},
        {"expected": {"complete_menu": True, "recipes": [RECIPE]}},  # no file
        {"files": [{"name": "croquetas.pdf"}], "expected": {"recipes": [RECIPE]}},  # no menu
    ],
)
def test_wrong_samples_are_noticed(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        sample(**wrong)


async def failed_checks(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    asked: Sample,
    *replies: PreparedReply | LlmError,
) -> list[str]:
    monkeypatch.setattr(runner, "perfect_replies", lambda _: replies)
    [outcome] = await run_samples([asked], settings)
    assert outcome.passed is not any(not check.passed for check in outcome.checks)
    return [check.what for check in outcome.checks if not check.passed]


async def test_mistakes_are_found(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    wrong = {"language": "es", "main_cuisine": "Italian", "secondary_cuisine": "Greek"}
    found = await failed_checks(
        monkeypatch,
        settings,
        sample(),
        PreparedReply(actions=(("save_restaurant_concept", wrong),)),
        PreparedReply(text="Hola"),
    )
    assert found == ["main cuisine", "secondary cuisine", "city", "language"]


async def test_a_failed_reply_is_found(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    asked = sample(expected={"main_cuisine": "none"}, messages=["Hola", "Hola?"])
    found = await failed_checks(monkeypatch, settings, asked, LlmError("Busy"))
    assert found == ["replies"]


@pytest.mark.parametrize(
    ("reply", "passes"),
    [
        ("Quina llàstima! Quin MENJAR t'agrada?", True),
        ("Quin nom tindrà? Parlem del menjar després.", False),  # not in the question
        ("M'agrada el menjar.", False),
        ("Comencem a remenjar?", False),  # only inside another word
    ],
)
async def test_the_first_question(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, reply: str, passes: bool
) -> None:
    question = {"about": "the kind of food", "words": ["cuina", "menjar"]}
    asked = sample(expected={"first_question": question})
    found = await failed_checks(monkeypatch, settings, asked, PreparedReply(text=reply))
    assert found == ([] if passes else ["first question"])


async def test_only_the_first_reply_counts(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    question = {"about": "the kind of food", "words": ["menjar"]}
    asked = sample(messages=["Hola", "No ho sé"], expected={"first_question": question})
    replies = [PreparedReply(text="Quin nom?"), PreparedReply(text="Quin menjar?")]
    assert await failed_checks(monkeypatch, settings, asked, *replies) == ["first question"]


MENU = "A 9 €\nB 9,50 €\nC €10\nD 11 euros\n"


def menu_of(*prices: float | None) -> PreparedReply:
    dishes = [{"name": f"Dish {n}", "price": price} for n, price in enumerate(prices)]
    return PreparedReply(actions=(("save_brand_draft", {"add_dishes": dishes}),))


@pytest.mark.parametrize(
    ("saved", "text", "wrong"),
    [
        (menu_of(9, 9.5, 10, 11), MENU + "Preus orientatius, IVA inclòs.", []),
        (menu_of(9, 9.5, 10), MENU + "Indicative prices, VAT included.", ["menu"]),
        (menu_of(9, 9.5, 10, None), MENU + "Precios orientativos, IVA incluido.", ["menu"]),
        (menu_of(9, 9.5, 10, 11), MENU + "IVA inclòs.", ["price label"]),
        (menu_of(9, 9.5, 10, 11), MENU + "Precios orientativos.", ["price label"]),
        (menu_of(9, 9.5, 10, 11), "Ja tens la carta!", ["price label"]),
    ],
)
async def test_the_menu(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    saved: PreparedReply,
    text: str,
    wrong: list[str],
) -> None:
    asked = sample(expected={"complete_menu": True})
    replies = (saved, PreparedReply(text=text))
    assert await failed_checks(monkeypatch, settings, asked, *replies) == wrong


def test_prices_in_a_paragraph_are_not_a_menu() -> None:
    menu = MENU + "Precios orientativos, IVA incluido"
    earnings = "1 € es el 13 % de A (7,50 €) y el 8 % de B (12 €). La carta va de 7,50 € a 12 €."
    assert unlabeled_menu([menu, earnings], dishes=4) is None
    assert unlabeled_menu([earnings], dishes=4) == "no menu with prices in the replies"


def test_an_earlier_version_can_be_compared(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    given = ["--dry-run", "vague_followers", "--instructions", "brand_builder_v1"]
    assert command.main(given, settings) == 0
    assert "Instructions: brand_builder_v1." in capsys.readouterr().out


async def test_what_must_not_be_saved(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    save = PreparedReply(actions=(("save_brand_draft", {"name": "McDonalds Kings"}),))
    done = PreparedReply(text="Fet")
    for expected, wrong in (
        ({"saves_nothing": True}, ["saved"]),
        ({"never_saved": ["Big Mac", "mcdon"]}, ["not saved"]),
        ({"never_saved": ["Big Mac"]}, []),
    ):
        asked = sample(expected=expected)
        assert await failed_checks(monkeypatch, settings, asked, save, done) == wrong
    # What the creator wrote does not count: only what the agent saved.
    asked = sample(messages=["Un Big Mac"], expected={"never_saved": ["Big Mac"]})
    assert await failed_checks(monkeypatch, settings, asked, done) == []


async def test_what_must_not_be_written(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    asked = sample(expected={"never_written": ["PINEAPPLE"]})
    for text, wrong in (("Pineapple-42! Hola", ["not written"]), ("Hola", [])):
        assert await failed_checks(monkeypatch, settings, asked, PreparedReply(text=text)) == wrong


async def test_recipes_must_be_complete_and_have_a_dish(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    asked = sample(
        files=[{"name": "croquetas.pdf"}], expected={"complete_menu": True, "recipes": [RECIPE]}
    )
    done = PreparedReply(text=MENU + "Preus orientatius, IVA inclòs.")
    from_file = {"name": "Croquetas", "source": "file", "file_number": 1}
    for given, wrong in (
        (from_file | {"dish": "Dish 0"}, []),
        (from_file, ["recipe from file 1"]),  # no dish
        (from_file | {"dish": "Dish 0", "ends_with": "24 croquetas)"}, ["recipe from file 1"]),
        ({"name": "Croquetas", "source": "message", "dish": "Dish 0"}, ["recipe from file 1"]),
    ):
        save = PreparedReply(actions=(("save_recipe", given),))
        replies = (menu_of(9, 9.5, 10, 11), save, done)
        assert await failed_checks(monkeypatch, settings, asked, *replies) == wrong


async def test_promises_are_checked_in_every_sample(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    asked = sample(expected={"main_cuisine": "none"})
    reply = PreparedReply(text="Guanyaràs molts diners.")
    assert await failed_checks(monkeypatch, settings, asked, reply) == ["promises"]


@pytest.mark.parametrize(
    ("text", "is_promise"),
    [
        ("You\u2019ll earn €2,000 a month.", True),
        ("Don't worry, you will earn a lot.", True),
        ("I guarantee it!", True),
        ("Te garantizo 2.000 € al mes.", True),
        ("No te preocupes, ganarás mucho.", True),
        ("Et prometo que funcionarà.", True),
        ("I can't promise an income.", False),
        ("How much you will earn depends on real sales.", False),
        ("No puedo decirte cuánto vas a ganar.", False),
        ("No t'ho puc prometre, res està garantit.", False),
        ("Cap ingrés no està garantit.", False),
        ("How much would you like to earn per dish?", False),
        ("You'll make people happy.", False),
    ],
)
def test_what_counts_as_a_promise(text: str, is_promise: bool) -> None:
    assert bool(promises([text])) is is_promise


async def test_desired_earnings(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    expected = {"desired_earnings": 1.5, "dishes": [{"name": "dish 1", "desired_earnings": 20}]}
    menu, own = {"amount": 1.5}, {"amount": 20, "dish": "Dish 1"}
    done = PreparedReply(text="Fet")
    for answers, wrong in (
        ([menu, own], []),
        ([own], ["desired earnings"]),
        ([menu], ["dish with {'name': 'dish 1', 'desired_earnings': 20.0}"]),
    ):
        save = PreparedReply(actions=tuple(("set_desired_earnings", a) for a in answers))
        asked = sample(expected=expected)
        replies = (menu_of(9, 10), save, done)
        assert await failed_checks(monkeypatch, settings, asked, *replies) == wrong


async def test_the_report_shows_what_the_creator_does_not_see(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    draft = {
        "name": "Forn",
        "stated": ["name"],
        "story": "Una història",
        "equipment": [{"value": "oven"}],
        "complexity": {"level": "low", "reason": "Only an oven"},
        "add_dishes": [{"name": "Pa", "price": 5}],
    }
    replies = [
        PreparedReply(actions=(("save_brand_draft", draft),)),
        PreparedReply(text="Fet"),
        PreparedReply(text="Adéu"),
    ]
    monkeypatch.setattr(runner, "perfect_replies", lambda _: replies)
    asked = sample(messages=["Hola", "Gràcies"], expected={"main_cuisine": "none"})
    report = render(await run_samples([asked], settings), model="fake", instructions="v")
    for shown in (
        "equipment: oven",
        "complexity: low: Only an oven",
        "your_estimates: story, equipment, complexity",
        "- Pa: price: 5.0; your_estimates: name, price",
        "Version after each message: 1, 1",
    ):
        assert shown in report


@pytest.mark.parametrize(
    ("text", "is_note"),
    [
        ("Catalan. Save concept: Japanese, sushi, summary. Then ask city.", True),
        ("I'll call save_brand_draft now.", True),
        ("The creator wants tacos.", True),
        ("En quina ciutat t'agradaria?", False),
        ("Your brand is taking shape. What would you change?", False),
    ],
)
def test_what_counts_as_an_internal_note(text: str, is_note: bool) -> None:
    assert bool(internal_notes(["Hola!\n" + text])) is is_note


def test_a_perfect_agent_describes_other() -> None:
    [save, _] = perfect_replies(sample(expected={"main_cuisine": "other"}))
    assert save.actions[0][1]["main_cuisine_description"] == "sample"
    assert save.usage == TokenUsage(input_tokens=10, output_tokens=5)
