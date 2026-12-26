"""The command: `uv run python -m evals`. It talks to the real Claude, which costs money."""

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence

from evals.report import render
from evals.runner import run_samples
from evals.samples import load_samples
from melio.infra.settings import Settings, get_settings
from melio.modules.ai.prompts import CURRENT_VERSION, versions


def main(arguments: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    """Returns 0 if every sample passed, 1 if one did not, and 2 if nothing was run."""
    parser = argparse.ArgumentParser(
        prog="python -m evals", description="Checks the agent with sample ideas."
    )
    parser.add_argument("samples", nargs="*", help="names of the samples to run (default: all)")
    parser.add_argument(
        "--dry-run", action="store_true", help="free: prepared replies instead of the real Claude"
    )
    parser.add_argument(
        "--instructions",
        choices=versions(),
        default=CURRENT_VERSION,
        help="version of the agent instructions, to compare them (default: the current one)",
    )
    given = parser.parse_args(arguments)

    found = {sample.name: sample for sample in load_samples()}
    if unknown := sorted(set(given.samples) - set(found)):
        return _refuse(f"Unknown samples: {', '.join(unknown)}. There are: {', '.join(found)}")
    names = given.samples or list(found)
    chosen = [sample for name, sample in found.items() if name in names]

    settings = settings or get_settings()
    if given.dry_run:
        provider, model = "fake", "fake"
    else:
        if os.environ.get("CI"):
            return _refuse("The real checks cost money, so they never run in CI. Use --dry-run")
        if not settings.anthropic_api_key:  # also empty, as in a copy of .env.example
            return _refuse("Put your ANTHROPIC_API_KEY in backend/.env, or use --dry-run")
        provider, model = "anthropic", settings.llm_model
        print(f"Asking {model} about {len(chosen)} samples. This costs money.", file=sys.stderr)
    # "test": only a temporary database, and no pauses between words.
    settings = settings.model_copy(
        update={
            "environment": "test",
            "llm_provider": provider,
            "agent_instructions": given.instructions,
        }
    )

    outcomes = asyncio.run(run_samples(chosen, settings))
    print(render(outcomes, model=model, instructions=given.instructions))
    return 0 if all(outcome.passed for outcome in outcomes) else 1


def _refuse(why: str) -> int:
    print(why, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
