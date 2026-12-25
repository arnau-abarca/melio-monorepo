"""The quality checks work, without the real Claude (task 2.23)."""

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from evals import __main__ as command
from evals import runner
from evals.runner import perfect_replies, run_samples
from evals.samples import Sample, load_samples
from melio.infra.settings import Settings
from melio.integrations.llm.fake import PreparedReply
from melio.modules.ai import LlmError, TokenUsage

EXPECTED = {"main_cuisine": "Greek", "secondary_cuisine": "none", "city": "Vic"}


def sample(**changes: object) -> Sample:
    fields = {"name": "s", "about": "A sample", "language": "ca", "messages": ["Un grec a Vic"]}
    return Sample.model_validate(fields | {"expected": EXPECTED} | changes)


def test_the_five_samples() -> None:
    samples = {s.name: s for s in load_samples()}
    assert len(samples) >= 5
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


def test_a_perfect_agent_describes_other() -> None:
    [save, _] = perfect_replies(sample(expected={"main_cuisine": "other"}))
    assert save.actions[0][1]["main_cuisine_description"] == "sample"
    assert save.usage == TokenUsage(input_tokens=10, output_tokens=5)
