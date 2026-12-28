"""The Nano Banana adapter, with sample responses and no network (task 5.2)."""

import asyncio
import io
import json
from base64 import b64encode
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from PIL import Image
from pydantic import SecretStr
from structlog.testing import capture_logs

from melio.infra.settings import Settings
from melio.integrations.images import gemini
from melio.integrations.images.fake import FakeImageGenerator
from melio.integrations.images.gemini import GeminiImageGenerator
from melio.main import create_image_generator
from melio.modules.ai import (
    GeneratedImage,
    ImageError,
    ImageGenerator,
    ImageRequest,
    ImageShape,
    ImageUsage,
)

type Handler = Callable[[httpx2.Request], httpx2.Response]

MODEL = "gemini-nano-banana-3"
LOGO = ImageRequest(
    prompt="A logo for La Yaya Pepi", shape=ImageShape.SQUARE, transparent_background=True
)
DISH = ImageRequest(prompt="Ham croquettes", shape=ImageShape.LANDSCAPE)
USAGE = {
    "promptTokenCount": 60,
    "candidatesTokenCount": 1130,
    "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": 1120}],
    "thoughtsTokenCount": 200,
}


def picture(kind: str, color: tuple[int, ...] = (200, 30, 30), mode: str = "RGB") -> bytes:
    saved = io.BytesIO()
    Image.new(mode, (8, 6), color).save(saved, kind)
    return saved.getvalue()


def part(data: bytes, media_type: str = "image/png", **more: Any) -> dict[str, Any]:
    return {"inlineData": {"mimeType": media_type, "data": b64encode(data).decode()}, **more}


def reply(*parts: dict[str, Any], reason: str = "STOP", **more: Any) -> httpx2.Response:
    candidate = {"content": {"role": "model", "parts": list(parts)}, "finishReason": reason}
    return httpx2.Response(200, json={"candidates": [candidate], "usageMetadata": USAGE, **more})


async def make(
    handler: Handler, request: ImageRequest = DISH, time_limit: float = 5.0
) -> GeneratedImage:
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    generator: ImageGenerator = GeminiImageGenerator(
        api_key="test-key", model=MODEL, time_limit=time_limit, http_client=client
    )
    async with client:
        return await generator.generate(request)


async def test_a_dish_image_is_kept_as_it_came() -> None:
    photo = picture("JPEG")
    made = await make(lambda _: reply(part(photo, "image/jpeg")))
    assert (made.data, made.media_type, made.model) == (photo, "image/jpeg", MODEL)
    # Ten tokens of text besides the image, and the thinking
    assert made.usage == ImageUsage(
        input_tokens=60, text_output_tokens=210, image_output_tokens=1120
    )


async def test_a_photo_in_another_format_becomes_a_jpeg() -> None:
    made = await make(lambda _: reply(part(picture("PNG"))))
    assert made.media_type == "image/jpeg"
    with Image.open(io.BytesIO(made.data)) as image:
        assert image.format == "JPEG"


async def test_a_logo_has_no_hidden_color() -> None:
    logo = Image.new("RGBA", (2, 1), (10, 200, 30, 0))
    logo.putpixel((1, 0), (10, 200, 30, 128))
    saved = io.BytesIO()
    logo.save(saved, "PNG")
    made = await make(lambda _: reply(part(saved.getvalue())), LOGO)
    assert made.media_type == "image/png"
    with Image.open(io.BytesIO(made.data)) as image:
        assert image.getpixel((0, 0)) == (0, 0, 0, 0)
        assert image.getpixel((1, 0)) == (10, 200, 30, 128)  # soft edges stay


async def test_a_logo_with_a_background_is_kept_and_noted() -> None:
    with capture_logs() as logs:
        made = await make(lambda _: reply(part(picture("JPEG"), "image/jpeg")), LOGO)
    assert [log["event"] for log in logs] == ["logo_not_transparent"]
    with Image.open(io.BytesIO(made.data)) as image:
        assert (image.format, image.mode) == ("PNG", "RGBA")


async def test_what_is_sent_to_google() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return reply(part(picture("PNG")))

    await make(handler, LOGO)
    await make(handler, DISH)
    logo, dish = (json.loads(request.content) for request in sent)
    assert sent[0].url.path.endswith(f"/models/{MODEL}:generateContent")
    assert sent[0].headers["x-goog-api-key"] == "test-key"
    assert "test-key" not in str(sent[0].url)
    [text] = logo["contents"][0]["parts"]
    assert text["text"] == LOGO.prompt + "\n\nThe background is transparent."
    # `background` and `task` are refused by the Gemini API (ADR 0005).
    assert logo["generationConfig"] == {
        "responseModalities": ["IMAGE"],
        "imageConfig": {"aspectRatio": "1:1", "imageSize": "1K"},
    }
    assert dish["contents"][0]["parts"] == [{"text": DISH.prompt}]
    assert dish["generationConfig"]["imageConfig"]["aspectRatio"] == "4:3"


async def test_sketches_are_not_the_image() -> None:
    sketch, final = picture("JPEG", (0, 0, 0)), picture("JPEG", (255, 255, 255))
    parts = [
        part(sketch, thought=True),
        {"text": "Here it is"},
        part(final),
        part(sketch, thought=True),
    ]
    assert (await make(lambda _: reply(*parts))).data == final


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (reply(reason="IMAGE_SAFETY"), "image_refused"),
        (httpx2.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}), "image_refused"),
        (reply({"text": "What style?"}), "image_unavailable"),
        (reply(reason="NO_IMAGE"), "image_unavailable"),
        (reply(part(b"not an image")), "image_unavailable"),
        (reply(part(picture("JPEG")[:-200], "image/jpeg")), "image_unavailable"),
        (httpx2.Response(200, json={}), "image_unavailable"),
    ],
)
async def test_a_reply_without_a_usable_image(response: httpx2.Response, code: str) -> None:
    with pytest.raises(ImageError) as failure:
        await make(lambda _: response)
    assert failure.value.code == code
    assert failure.value.usage is not None


@pytest.mark.parametrize("error", [SyntaxError("broken PNG file"), ValueError("bad chunk")])
async def test_a_damaged_image_keeps_its_cost(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pillow does not only raise `OSError`."""

    def fails(_: Image.Image) -> None:
        raise error

    data = picture("JPEG")
    monkeypatch.setattr("PIL.ImageFile.ImageFile.load", fails)
    with pytest.raises(ImageError) as failure:
        await make(lambda _: reply(part(data, "image/jpeg")))
    assert failure.value.code == "image_unavailable"
    assert failure.value.usage is not None
    assert failure.value.usage.image_output_tokens == 1120


async def test_a_failed_image_can_cost_something() -> None:
    with pytest.raises(ImageError) as failure:
        await make(lambda _: reply(reason="IMAGE_SAFETY"))
    assert failure.value.usage is not None
    assert failure.value.usage.input_tokens == 60


@pytest.mark.parametrize(
    ("status", "code", "calls"),
    [
        (400, "image_misconfigured", 1),
        (403, "image_misconfigured", 1),
        (429, "image_unavailable", 3),
        (503, "image_unavailable", 3),
    ],
)
async def test_failures(
    monkeypatch: pytest.MonkeyPatch, status: int, code: str, calls: int
) -> None:
    async def no_pause(_: float) -> None: ...

    monkeypatch.setattr(asyncio, "sleep", no_pause)
    asked = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal asked
        asked += 1
        body = {"error": {"code": status, "message": "about: Ham croquettes", "status": "X"}}
        return httpx2.Response(status, json=body)

    with capture_logs() as logs, pytest.raises(ImageError) as failure:
        await make(handler)
    assert (failure.value.code, asked) == (code, calls)
    [log] = [log for log in logs if log["event"] == "image_failed"]
    assert log["status"] == status
    assert "croquettes" not in str(logs) + str(failure.value)


async def test_no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    async def no_pause(_: float) -> None: ...

    monkeypatch.setattr(asyncio, "sleep", no_pause)

    def handler(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no network")

    with pytest.raises(ImageError) as failure:
        await make(handler)
    assert failure.value.code == "image_unavailable"


async def test_the_time_limit() -> None:
    async def handler(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(5)
        raise AssertionError("It should have stopped")

    with pytest.raises(ImageError) as failure:
        await make(handler, time_limit=0.05)  # type: ignore[arg-type]
    assert failure.value.code == "image_unavailable"
    assert gemini.TIME_LIMIT > gemini.ATTEMPT_LIMIT


async def test_which_generator_is_used(settings: Settings) -> None:
    assert isinstance(create_image_generator(settings), FakeImageGenerator)
    real = settings.model_copy(
        update={"image_provider": "gemini", "gemini_api_key": SecretStr("test-key")}
    )
    generator = create_image_generator(real)
    assert isinstance(generator, GeminiImageGenerator)
    assert generator.model == MODEL
    await generator.close()
    with pytest.raises(ValueError, match="No price"):
        create_image_generator(real.model_copy(update={"image_model": "unknown"}))
