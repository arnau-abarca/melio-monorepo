"""The report that the command prints."""

from collections.abc import Sequence
from dataclasses import asdict

from evals.runner import Outcome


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


def _sample(outcome: Outcome) -> list[str]:
    sample = outcome.sample
    result = "PASSED" if outcome.passed else "FAILED"
    lines = [f"=== {sample.name}: {result} ({dollars(outcome.cost_micro_usd)})", sample.about, ""]
    for message in outcome.messages:
        author = "Creator" if message.from_creator else "Agent"
        lines.append(f"  {author}: " + message.text.replace("\n", "\n    "))
    if outcome.saved is not None:
        saved = {k: v for k, v in asdict(outcome.saved).items() if k != "still_missing" and v}
        lines += ["", "  Saved: " + (", ".join(f"{k}: {v}" for k, v in saved.items()) or "nothing")]
    for check in outcome.checks:
        if check.passed:
            lines.append(f"  [ok] {check.what}: {check.found}")
        else:
            lines.append(f"  [FAILED] {check.what}: expected {check.expected}, got {check.found}")
    return lines
