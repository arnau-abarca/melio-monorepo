"""The conversation in the terminal, without the real Claude (task 3.16)."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr

from evals import chat
from evals.samples import FILES_DIR
from melio import main, worker
from melio.infra.settings import Settings
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.llm.fake import FakeLlmProvider, PreparedReply
from melio.modules.ai import ImageError, LlmError
from tests.integration.test_accept_concept import COMPLETE
from tests.integration.test_studio_brands import CONCEPT

WAIT = "wait"


@pytest.fixture(autouse=True)
def application_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if the person running the tests has it open."""
    monkeypatch.setattr(chat, "is_application_running", lambda: False)


def write(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    """What the person types. Then they press Ctrl+D."""
    typed: Iterator[str] = iter(lines)

    def answer(_: str) -> str:
        try:
            line = next(typed)
            if line == WAIT:
                time.sleep(0.6)  # the images go on while the person thinks
                return ""
            return line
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


def test_a_separate_worker_is_refused(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """It could make paid images in a conversation that is meant to be free."""
    apart = settings.model_copy(update={"worker_in_api": False})
    assert chat.main(["--free"], apart) == 2
    assert "melio-worker" in capsys.readouterr().err


def test_from_the_idea_to_the_chosen_logo(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the founder does in task 5.15, for free."""
    replies = [
        PreparedReply(actions=(("save_restaurant_concept", CONCEPT),)),
        PreparedReply(text="Tell me more"),
        PreparedReply(actions=(("save_brand_draft", COMPLETE),)),
        PreparedReply(text="Here is your brand"),
        PreparedReply(text="They look promising"),
    ]
    monkeypatch.setattr(main, "create_llm", lambda _: FakeLlmProvider(replies))
    monkeypatch.setattr(worker, "AT_ONCE", 1)  # so that the first one is the one that fails
    generator = FakeImageGenerator([ImageError("Busy")])
    monkeypatch.setattr(main, "create_image_generator", lambda _: generator)
    write(
        monkeypatch,
        "/images", "Greek tacos", "/accept", "Go on", "/accept", "How are they?", WAIT,
        f"/file {FILES_DIR / 'croquetas.pdf'}",
        "/logo 1", "/logo file 1", "/logo two", "/logo file 9", "/retry 2", "/retry 99",
        "/retry 1", WAIT, "/logo 1", "/images", "/logo 2", "/brand",
    )  # fmt: skip
    assert chat.main(["--free"], settings) == 0

    shown = capsys.readouterr().out
    assert "No images yet" in shown
    assert "[The written concept is not complete yet. Missing: Brand name" in shown
    assert "[The concept is accepted, with 8 images." in shown
    assert "Agent: They look promising" in shown
    assert "  1. logo 1: failed (image_unavailable). To make it again: /retry 1" in shown
    assert shown.count("[There is no finished logo or attached file with this number]") == 2
    assert "[The logo must be an image that can be opened" in shown
    assert "[Write /logo 2 or /logo file 1]" in shown
    assert "[This image is succeeded]" in shown
    assert "[There is no image with this number. Write /images to see the list]" in shown
    assert "[It is being made again]" in shown
    assert shown.count("[This is now the logo of the brand") == 2

    [folder] = (settings.data_dir / "evals").glob("images_*")
    images = sorted(path.name for path in folder.iterdir())
    assert images[:4] == ["01_logo.png", "02_logo.png", "03_logo.png", "04_main.jpg"]
    assert len(images) == 8
    [saved] = (settings.data_dir / "evals").glob("chat_*.txt")
    text = saved.read_text(encoding="utf-8")
    assert f"  2. logo 2: ready, {folder / '02_logo.png'} (chosen as the logo)\n" in text
    assert "  5. dish Dish 0: ready" in text


def test_it_waits_for_the_images_before_finishing(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    actions = (("save_restaurant_concept", CONCEPT), ("save_brand_draft", COMPLETE))
    replies = [PreparedReply(actions=actions), PreparedReply(text="Done")]
    monkeypatch.setattr(main, "create_llm", lambda _: FakeLlmProvider(replies))
    monkeypatch.setattr(main, "create_image_generator", lambda _: FakeImageGenerator(pause=0.2))
    write(monkeypatch, "Greek tacos", "/accept", "/exit")
    assert chat.main(["--free"], settings) == 0
    assert "Waiting for 8 images that are being made..." in capsys.readouterr().out
    [saved] = (settings.data_dir / "evals").glob("chat_*.txt")
    assert saved.read_text(encoding="utf-8").count(": ready, ") == 8


def test_what_stops_it_before_paying(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    keys = settings.model_copy(update={"anthropic_api_key": SecretStr("not real")})
    assert chat.main([], keys) == 2
    assert "GEMINI_API_KEY" in capsys.readouterr().err

    keys = keys.model_copy(update={"gemini_api_key": SecretStr("not real")})
    monkeypatch.setattr(chat, "is_application_running", lambda: True)
    assert chat.main([], keys) == 2
    assert "Stop the application" in capsys.readouterr().err

    async def two(_: chat.Chat) -> int:
        return 2

    monkeypatch.setattr(chat, "is_application_running", lambda: False)
    monkeypatch.setattr(chat.Chat, "unfinished_of_others", two)
    assert chat.main([], keys) == 2
    assert "2 unfinished images of other brands" in capsys.readouterr().err


def test_from_the_idea_to_the_confirmed_brand(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the founder does in task 6.13, for free."""
    replies = [
        PreparedReply(
            actions=(
                ("save_restaurant_concept", CONCEPT | {"city": "Val\u00e8ncia"}),
                ("save_brand_draft", COMPLETE),
                ("set_desired_earnings", {"amount": 1.5}),
            )
        ),
        PreparedReply(text="Here is your brand"),
    ]
    monkeypatch.setattr(main, "create_llm", lambda _: FakeLlmProvider(replies))
    write(
        monkeypatch,
        "Greek tacos", "/confirm", "/accept", WAIT, "/logo 2",
        "/followers", "/followers many", "/followers 10k_to_50k",
        "/audience", "/audience ana@example.com", "/audience bcn", "/audience Not sure",
        "/brand", "/confirm", "/logo 1", "/brand",
    )  # fmt: skip
    assert chat.main(["--free"], settings) == 0

    shown = capsys.readouterr().out
    assert "[The brand is not complete yet. Missing: Logo, Follower range and main" in shown
    assert shown.count("[Write /followers and one of these: under_1k, 1k_to_5k") == 2
    assert "[Your follower range is saved: 10k_to_50k]" in shown
    assert "[Write /audience and a city, or /audience not sure]" in shown
    assert "[Your main audience is saved: Barcelona]" in shown
    assert "[Your main audience is saved: not sure]" in shown
    assert shown.count("    status: draft") == 1
    assert "[The brand is confirmed, and HQ can find it. Its ID is " in shown
    assert "[A confirmed brand cannot be changed]" in shown
    [saved] = (settings.data_dir / "evals").glob("chat_*.txt")
    assert "    status: confirmed" in saved.read_text(encoding="utf-8")
