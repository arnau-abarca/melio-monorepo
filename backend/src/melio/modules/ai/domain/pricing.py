"""What each AI run (task 2.8, choice C5) and each image (task 5.2) costs, in millionths of a
dollar."""

from dataclasses import dataclass

from melio.modules.ai.ports import ImageUsage, TokenUsage

_PER_MILLION = 1_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelPrice:
    """Millionths of a dollar per million tokens, so $4 is 4_000_000. Always whole numbers."""

    input: int
    cache_write: int  # saving history for five minutes: 1.25 times the input price
    cache_read: int  # reusing it
    output: int


_OPUS = ModelPrice(input=4_000_000, cache_write=5_000_000, cache_read=200_000, output=20_000_000)
_SONNET = ModelPrice(input=2_000_000, cache_write=2_500_000, cache_read=100_000, output=10_000_000)

# Anthropic's published prices, checked in December 2026. Update them here if they change:
# the cost of earlier runs is stored and does not move.
PRICES = {
    "claude-opus-5-5": _OPUS,
    "claude-opus-5-6": _OPUS,
    "claude-sonnet-5-5": _SONNET,
    "fake": ModelPrice(input=0, cache_write=0, cache_read=0, output=0),
}


def price_of(model: str) -> ModelPrice:
    try:
        return PRICES[model]
    except KeyError:
        raise ValueError(f"No price for the model {model}: add it to pricing.py") from None


def cost_in_micro_usd(model: str, usage: TokenUsage) -> int:
    """Rounded up once, at the end, so a run never looks cheaper than it was."""
    price = price_of(model)
    total = (
        usage.input_tokens * price.input
        + usage.cache_write_tokens * price.cache_write
        + usage.cache_read_tokens * price.cache_read
        + usage.output_tokens * price.output
    )
    return -(-total // _PER_MILLION)


@dataclass(frozen=True, slots=True, kw_only=True)
class ImagePrice:
    """Like `ModelPrice`: millionths of a dollar per million tokens."""

    input: int
    text_output: int  # thinking included
    image_output: int


# Google's published prices for the paid tier, checked in December 2026. An image of 1K has
# 1,120 tokens, so it costs $0.0336 and a little more for the text.
IMAGE_PRICES = {
    "gemini-nano-banana-3": ImagePrice(
        input=1_500_000, text_output=7_500_000, image_output=30_000_000
    ),
    "fake": ImagePrice(input=0, text_output=0, image_output=0),
}


def image_price_of(model: str) -> ImagePrice:
    try:
        return IMAGE_PRICES[model]
    except KeyError:
        raise ValueError(f"No price for the image model {model}: add it to pricing.py") from None


def image_cost_in_micro_usd(model: str, usage: ImageUsage) -> int:
    """Rounded up, like the cost of a run."""
    price = image_price_of(model)
    total = (
        usage.input_tokens * price.input
        + usage.text_output_tokens * price.text_output
        + usage.image_output_tokens * price.image_output
    )
    return -(-total // _PER_MILLION)
