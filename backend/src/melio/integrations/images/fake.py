"""A free stand-in for the image generator, with a sample image (task 5.1)."""

import asyncio
import hashlib
import io
from collections.abc import Iterable

from PIL import Image, ImageDraw

from melio.modules.ai import (
    GeneratedImage,
    ImageError,
    ImageRequest,
    ImageShape,
    ImageUsage,
)

FAKE_IMAGE_MODEL = "fake"

_SIZES = {ImageShape.SQUARE: (512, 512), ImageShape.LANDSCAPE: (512, 384)}


class FakeImageGenerator:
    """Draws a circle. Its color depends on the prompt, to tell the images of a brand apart.

    Each prepared `ImageError` is raised once, in order, and `None` lets one image succeed.
    After them every image succeeds. `requests` keeps everything it was asked, so tests can
    check what would reach the provider.
    """

    def __init__(
        self,
        outcomes: Iterable[ImageError | None] = (),
        *,
        pause: float = 0,  # seconds before each image, to look like a real one
    ) -> None:
        self._outcomes = list(outcomes)
        self._pause = pause
        self.requests: list[ImageRequest] = []

    @property
    def model(self) -> str:
        return FAKE_IMAGE_MODEL

    def prepare(self, *outcomes: ImageError | None) -> None:
        """Adds outcomes to the next images."""
        self._outcomes += outcomes

    async def close(self) -> None:
        pass

    async def generate(self, request: ImageRequest) -> GeneratedImage:
        self.requests.append(request)
        # Taken before the pause, so that several images at once keep their order.
        outcome = self._outcomes.pop(0) if self._outcomes else None
        if self._pause:
            await asyncio.sleep(self._pause)
        if outcome is not None:
            raise outcome
        return GeneratedImage(
            data=_sample(request),
            media_type="image/png" if request.transparent_background else "image/jpeg",
            usage=ImageUsage(input_tokens=10, image_output_tokens=5),
            model=FAKE_IMAGE_MODEL,
        )


def _sample(request: ImageRequest) -> bytes:
    red, green, blue = hashlib.sha256(request.prompt.encode()).digest()[:3]
    width, height = _SIZES[request.shape]
    if request.transparent_background:
        image, kind = Image.new("RGBA", (width, height), (0, 0, 0, 0)), "PNG"
    else:
        image, kind = Image.new("RGB", (width, height), "white"), "JPEG"
    ImageDraw.Draw(image).circle((width // 2, height // 2), height // 3, fill=(red, green, blue))
    saved = io.BytesIO()
    image.save(saved, kind)
    return saved.getvalue()
