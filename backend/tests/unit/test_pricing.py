"""The cost of each AI run (task 2.8)."""

import pytest

from melio.infra.settings import Settings
from melio.modules.ai import ImageUsage, TokenUsage
from melio.modules.ai.domain.pricing import (
    PRICES,
    cost_in_micro_usd,
    image_cost_in_micro_usd,
    price_of,
)

MILLION = 1_000_000


@pytest.mark.parametrize(
    ("usage", "dollars"),
    [
        (TokenUsage(input_tokens=MILLION), 4),
        (TokenUsage(cache_write_tokens=MILLION), 5),
        (TokenUsage(cache_read_tokens=MILLION), 0.2),
        (TokenUsage(output_tokens=MILLION), 20),
    ],
)
def test_each_kind_of_token_has_its_price(usage: TokenUsage, dollars: float) -> None:
    assert cost_in_micro_usd("claude-opus-5-5", usage) == dollars * MILLION


def test_a_known_turn() -> None:
    usage = TokenUsage(
        input_tokens=100, cache_write_tokens=400, cache_read_tokens=2000, output_tokens=300
    )
    # 100 x $4 + 400 x $5 + 2000 x $0.20 + 300 x $20, per million: $0.0088
    assert cost_in_micro_usd("claude-opus-5-5", usage) == 8_800
    assert cost_in_micro_usd("claude-sonnet-5-5", usage) == 4_400


def test_matches_the_phase_0_trial() -> None:
    """ADR 0005: about 2,300 input and 360 to 410 output tokens cost $0.016 to $0.017."""
    low = cost_in_micro_usd("claude-opus-5-5", TokenUsage(input_tokens=2300, output_tokens=360))
    high = cost_in_micro_usd("claude-opus-5-5", TokenUsage(input_tokens=2300, output_tokens=410))
    assert 16_000 <= low < high < 17_500


def test_rounded_up_once() -> None:
    assert cost_in_micro_usd("claude-opus-5-5", TokenUsage(cache_read_tokens=1)) == 1
    assert cost_in_micro_usd("claude-opus-5-5", TokenUsage(cache_read_tokens=6)) == 2
    assert cost_in_micro_usd("claude-opus-5-5", TokenUsage()) == 0


def test_the_test_version_is_free() -> None:
    usage = TokenUsage(input_tokens=MILLION, output_tokens=MILLION)
    assert cost_in_micro_usd("fake", usage) == 0


def test_a_model_without_a_price_is_refused() -> None:
    with pytest.raises(ValueError, match="claude-unknown"):
        price_of("claude-unknown")


def test_the_default_model_has_a_price() -> None:
    assert Settings.model_fields["llm_model"].default in PRICES


def test_the_cost_of_an_image() -> None:
    image = ImageUsage(image_output_tokens=1120)
    assert image_cost_in_micro_usd("gemini-nano-banana-3", image) == 33_600  # $0.0336
    usage = ImageUsage(input_tokens=60, text_output_tokens=210, image_output_tokens=1120)
    # 60 x $1.50 + 210 x $7.50 + 1120 x $30, per million
    assert image_cost_in_micro_usd("gemini-nano-banana-3", usage) == 90 + 1575 + 33_600
    assert image_cost_in_micro_usd("fake", usage) == 0
    with pytest.raises(ValueError, match="No price for the image model"):
        image_cost_in_micro_usd("unknown", usage)
