"""The free test version of the image generator (task 5.1)."""

import io

import pytest
from PIL import Image

from melio.integrations.images.fake import FakeImageGenerator
from melio.modules.ai import (
    GeneratedImage,
    ImageError,
    ImageGenerator,
    ImageRequest,
    ImageShape,
)

LOGO = ImageRequest(
    prompt="A logo for La Yaya Pepi", shape=ImageShape.SQUARE, transparent_background=True
)
DISH = ImageRequest(prompt="Ham croquettes", shape=ImageShape.LANDSCAPE)


async def make(generator: ImageGenerator, request: ImageRequest) -> GeneratedImage:
    """Through the socket, so mypy checks that the test version fits it."""
    return await generator.generate(request)


async def test_a_logo_is_a_png_with_a_transparent_background() -> None:
    fake = FakeImageGenerator()
    made = await make(fake, LOGO)
    with Image.open(io.BytesIO(made.data)) as image:
        assert (image.format, image.size, image.mode) == ("PNG", (512, 512), "RGBA")
        assert image.getpixel((0, 0)) == (0, 0, 0, 0)
        middle = image.getpixel((256, 256))
        assert isinstance(middle, tuple)
        assert middle[3] == 255
    assert (made.media_type, made.model) == ("image/png", fake.model)
    assert fake.requests == [LOGO]


async def test_a_dish_is_a_landscape_jpeg() -> None:
    made = await make(FakeImageGenerator(), DISH)
    with Image.open(io.BytesIO(made.data)) as image:
        assert (image.format, image.size) == ("JPEG", (512, 384))
    assert made.media_type == "image/jpeg"


async def test_each_prompt_has_its_own_image() -> None:
    fake = FakeImageGenerator()
    other = ImageRequest(prompt="Cod croquettes", shape=ImageShape.LANDSCAPE)
    assert (await make(fake, DISH)).data == (await make(fake, DISH)).data
    assert (await make(fake, DISH)).data != (await make(fake, other)).data


async def test_can_fail_and_then_succeed() -> None:
    fake = FakeImageGenerator([ImageError("The image could not be made")])
    with pytest.raises(ImageError) as failure:
        await make(fake, LOGO)
    assert failure.value.code == "image_unavailable"
    assert (await make(fake, LOGO)).data
    assert fake.requests == [LOGO, LOGO]  # failed ones are recorded too


async def test_can_fail_only_the_second_one() -> None:
    fake = FakeImageGenerator()
    fake.prepare(None, ImageError("The image could not be made"))
    assert (await make(fake, LOGO)).data
    with pytest.raises(ImageError):
        await make(fake, DISH)
