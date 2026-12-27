"""The report that the command prints."""

from collections.abc import Sequence
from typing import Any

from evals.runner import Outcome
from melio.modules.ai import VisibleMessage
from melio.modules.brands import BrandForAi


def dollars(micro_usd: int) -> str:
    return f"${micro_usd / 1_000_000:.4f}"


def render(outcomes: Sequence[Outcome], *, model: str, instructions: str) -> str:
    lines = [f"Model: {model}. Instructions: {instructions}."]
    for outcome in outcomes:
        lines += ["", *_sample(outcome)]
    passed = sum(outcome.passed for outcome in outcomes)
    total = dollars(sum(outcome.cost_micro_usd for outcome in outcomes))
    lines += ["", f"{passed} of {len(outcomes)} samples passed. Total cost: {total}"]
    return "\n".join(lines)


def message_lines(messages: Sequence[VisibleMessage]) -> list[str]:
    return [
        f"  {'Creator' if message.from_creator else 'Agent'}: "
        + message.text.replace("\n", "\n    ")
        for message in messages
    ]


def saved_lines(brand: BrandForAi) -> list[str]:
    """Everything, also what the agent never tells the creator, such as the equipment."""
    known = {k: v for k, v in {**brand.restaurant_concept, **brand.brand}.items() if v}
    if not known and not brand.menu:
        return ["  Saved: nothing"]
    lines = ["  Saved:", *(f"    {name}: {_text(value)}" for name, value in known.items())]
    for dish in brand.menu:
        details = "; ".join(f"{k}: {_text(v)}" for k, v in dish.items() if k != "name")
        lines.append(f"    - {dish['name']}: {details}")
    lines.append(f"    desired_earnings: {brand.desired_earnings}")
    missing = [code for stage in brand.still_missing.values() for code in stage]
    return [*lines, f"    still_missing: {_text(missing) or 'nothing'}"]


def _text(value: Any) -> str:
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


def _sample(outcome: Outcome) -> list[str]:
    sample = outcome.sample
    result = "PASSED" if outcome.passed else "FAILED"
    lines = [f"=== {sample.name}: {result} ({dollars(outcome.cost_micro_usd)})", sample.about, ""]
    lines += message_lines(outcome.messages)
    if outcome.saved is not None:
        lines += ["", *saved_lines(outcome.saved)]
    if any(outcome.versions):
        lines.append(f"  Version after each message: {', '.join(map(str, outcome.versions))}")
    lines.append("")
    for check in outcome.checks:
        if check.passed:
            lines.append(f"  [ok] {check.what}: {check.found}")
        else:
            lines.append(f"  [FAILED] {check.what}: expected {check.expected}, got {check.found}")
    return lines
