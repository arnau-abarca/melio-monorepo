"""The Nano Banana adapter (task 5.2). The only place that uses the Google Gen AI SDK."""

import asyncio
import io
from collections.abc import Iterator

import httpx2
import structlog
from google import genai
from google.genai import errors, types
from PIL import Image

from melio.modules.ai import (
    GeneratedImage,
    ImageError,
    ImageRequest,
    ImageShape,
    ImageUsage,
)

logger = structlog.get_logger("melio.images")

SIZE = "1K"  # about 1024 x 1024. Bigger ones cost more
ATTEMPTS = 3  # by the SDK, with pauses, and only when the service is busy or fails
ATTEMPT_LIMIT = 90.0  # seconds. An image normally takes 10 to 25
TIME_LIMIT = 180.0  # seconds for one image, retries included

_ASPECT_RATIOS = {ImageShape.SQUARE: "1:1", ImageShape.LANDSCAPE: "4:3"}

# With the Gemini API, transparency is asked for in words (ADR 0005).
_TRANSPARENT = "\n\nThe background is transparent."

# The rules of the service do not allow this image. The same request would be refused again.
_REFUSED = {
    types.FinishReason.SAFETY,
    types.FinishReason.RECITATION,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.PROHIBITED_CONTENT,
    types.FinishReason.SPII,
    types.FinishReason.IMAGE_SAFETY,
    types.FinishReason.IMAGE_PROHIBITED_CONTENT,
    types.FinishReason.IMAGE_RECITATION,
}


class GeminiImageGenerator:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        time_limit: float = TIME_LIMIT,
        http_client: httpx2.AsyncClient | None = None,
    ) -> None:
        self._model = model
        self._time_limit = time_limit
        self._client = genai.Client(
            vertexai=False,
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(ATTEMPT_LIMIT * 1000),
                retry_options=types.HttpRetryOptions(attempts=ATTEMPTS),
                httpx_async_client=http_client,
            ),
        )

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        await self._client.aio.aclose()

    async def generate(self, request: ImageRequest) -> GeneratedImage:
        prompt = request.prompt + (_TRANSPARENT if request.transparent_background else "")
        try:
            async with asyncio.timeout(self._time_limit):
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(
                            aspect_ratio=_ASPECT_RATIOS[request.shape], image_size=SIZE
                        ),
                    ),
                )
        except (errors.APIError, httpx2.HTTPError, TimeoutError) as error:
            raise _image_error(error) from error

        usage = _usage(response.usage_metadata)
        images = list(_images(response))
        if not images:
            raise _without_image(response, usage)
        try:
            # The last one is the final image.
            data = await asyncio.to_thread(
                _clean_logo if request.transparent_background else _photo, images[-1]
            )
        except Exception as error:
            # Pillow raises many kinds for a damaged image, such as SyntaxError or ValueError.
            # It is already paid for, so its cost must always get out of here.
            logger.warning("image_not_readable", error=type(error).__name__)
            raise ImageError(_TRY_AGAIN, usage=usage) from error
        return GeneratedImage(
            data=data,
            media_type="image/png" if request.transparent_background else "image/jpeg",
            usage=usage,
            model=self._model,
        )


_TRY_AGAIN = "The image could not be made right now. Please try again"


def _images(response: types.GenerateContentResponse) -> Iterator[bytes]:
    for candidate in response.candidates or []:
        for part in (candidate.content and candidate.content.parts) or []:
            # The model can also return the sketches that it made while thinking.
            if part.inline_data and part.inline_data.data and not part.thought:
                yield part.inline_data.data


def _usage(usage: types.GenerateContentResponseUsageMetadata | None) -> ImageUsage:
    if usage is None:
        return ImageUsage()
    output = usage.candidates_token_count or 0
    details = usage.candidates_tokens_details
    # Without details everything counts as image, so that it never looks cheaper than it was.
    image = output
    if details:
        image = sum(d.token_count or 0 for d in details if d.modality == types.MediaModality.IMAGE)
    return ImageUsage(
        input_tokens=usage.prompt_token_count or 0,
        text_output_tokens=max(output - image, 0) + (usage.thoughts_token_count or 0),
        image_output_tokens=image,
    )


def _without_image(response: types.GenerateContentResponse, usage: ImageUsage) -> ImageError:
    reasons = [candidate.finish_reason for candidate in response.candidates or []]
    blocked = response.prompt_feedback.block_reason if response.prompt_feedback else None
    logger.warning(
        "image_missing",
        reasons=[reason.name for reason in reasons if reason],
        blocked=blocked.name if blocked else None,
    )
    if blocked or any(reason in _REFUSED for reason in reasons):
        return ImageError(
            "The image service does not allow this image", code="image_refused", usage=usage
        )
    return ImageError(_TRY_AGAIN, usage=usage)


def _clean_logo(data: bytes) -> bytes:
    """As a PNG, without the hidden color that transparent pixels have and some tools show."""
    with Image.open(io.BytesIO(data)) as image:
        logo = image.convert("RGBA")
    alpha = logo.getchannel("A")
    if alpha.getextrema()[0] == 255:
        logger.warning("logo_not_transparent")  # still useful, and it is already paid for
    clean = Image.new("RGBA", logo.size)
    clean.paste(logo, mask=alpha.point(lambda value: 255 if value else 0))
    return _saved(clean, "PNG")


def _photo(data: bytes) -> bytes:
    """As it came, if it is a JPEG."""
    with Image.open(io.BytesIO(data)) as image:
        if image.format == "JPEG":
            image.load()  # fails if it is damaged
            return data
        return _saved(image.convert("RGB"), "JPEG")


def _saved(image: Image.Image, kind: str) -> bytes:
    saved = io.BytesIO()
    image.save(saved, kind)
    return saved.getvalue()


def _image_error(error: Exception) -> ImageError:
    # Only the kind of error: the provider's text could repeat what the creator wrote.
    status = error.code if isinstance(error, errors.APIError) else None
    logger.warning("image_failed", error=type(error).__name__, status=status)
    if status is not None and 400 <= status < 500 and status not in (408, 429):
        # Such as a wrong key or an invalid request: trying again won't help.
        return ImageError("The image service is not set up correctly", code="image_misconfigured")
    return ImageError(_TRY_AGAIN)
