"""What each AI run costs (task 2.8, choice C5), in millionths of a dollar."""

from dataclasses import dataclass

from melio.modules.ai.ports import TokenUsage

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
