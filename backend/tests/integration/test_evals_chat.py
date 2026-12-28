"""The conversation in the terminal, without the real Claude (task 3.16)."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from evals import chat
from evals.samples import FILES_DIR
from melio import main
from melio.infra.settings import Settings
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.modules.ai import LlmError


def write(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    """What the person types. Then they press Ctrl+D."""
    typed: Iterator[str] = iter(lines)

    def answer(_: str) -> str:
        try:
            return next(typed)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", answer)


def test_a_conversation(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    concept = {"language": "ca", "main_cuisine": "Greek"}
    replies = [
        LlmError("Busy"),
        PreparedReply(actions=(("save_restaurant_concept", concept),)),
        PreparedReply(text="Un grec, doncs."),
    ]
    monkeypatch.setattr(main, "create_llm", lambda _: FakeLlmProvider(replies))
    write(monkeypatch, "Un grec", "/retry", "", "/brand", "/retry", "/unknown")
    assert chat.main(["--free", "--instructions", "brand_builder_v1"], settings) == 0

    shown = capsys.readouterr().out
    assert "Write /retry." in shown
    assert "Agent: Un grec, doncs." in shown
    assert "main_cuisine: Greek" in shown
    assert "[There is no unanswered message to retry]" in shown
    [saved] = (settings.data_dir / "evals").iterdir()
    text = saved.read_text(encoding="utf-8")
    assert "Instructions: brand_builder_v1." in text
    assert "  Creator: Un grec\n  Agent: Un grec, doncs.\n" in text
    assert "main_cuisine: Greek" in text


def test_attaching_files(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dish = {"add_dishes": [{"name": "Croquetas", "price": 9}]}
    recipe = {"name": "Croquetas", "source": "file", "file_number": 1, "dish": "Croquetas"}
    replies = [
        PreparedReply(actions=(("save_brand_draft", dish), ("save_recipe", recipe))),
        PreparedReply(text="Desada!"),
    ]
    monkeypatch.setattr(main, "create_llm", lambda _: FakeLlmProvider(replies))
    write(
        monkeypatch,
        f"/file '{FILES_DIR / 'croquetas.pdf'}'",
        f"/file {FILES_DIR / 'damaged.docx'}",
        f"/file {tmp_path / 'missing.pdf'}",
        f"/file {FILES_DIR.parent / 'file_pdf_recipe.toml'}",
        "La recepta de la meva àvia",
        "/brand",
    )
    assert chat.main(["--free"], settings) == 0

    shown = capsys.readouterr().out
    assert "[croquetas.pdf: attached. The agent sees it with your next message.]" in shown
    assert "[damaged.docx: cannot be read (damaged)." in shown
    assert "[This file cannot be opened: No such file or directory]" in shown
    assert "      | - Una pizca de nuez moscada, sin pasarse!!" in shown
    [saved] = (settings.data_dir / "evals").iterdir()
    text = saved.read_text(encoding="utf-8")
    assert "  File 1: croquetas.pdf, attached\n  File 2: damaged.docx, cannot be read" in text


def test_nothing_is_saved_if_nobody_writes(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    write(monkeypatch, "/exit")
    assert chat.main(["--free"], settings) == 0
    assert not (settings.data_dir / "evals").exists()


def test_the_real_claude_needs_a_key(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert chat.main([], settings) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err
