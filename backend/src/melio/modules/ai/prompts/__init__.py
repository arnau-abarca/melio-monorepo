"""The agent's written instructions (tasks 2.10, 3.13, 4.11, 5.11 and 6.3), one file per version.

Every AI run records its version. Once creators have used a version, do not edit it: add
a new file with the next number and change `CURRENT_VERSION`.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# v3, v4 and v5 were tried and deleted (task 3.16), and their numbers are not used again: the
# conversations of those trials are still recorded with them.
CURRENT_VERSION = "brand_builder_v8"


@dataclass(frozen=True, slots=True)
class Instructions:
    version: str
    text: str


def versions() -> list[str]:
    return sorted(path.stem for path in Path(__file__).parent.glob("brand_builder_v*.md"))


@lru_cache
def load_instructions(version: str = CURRENT_VERSION) -> Instructions:
    text = Path(__file__).with_name(f"{version}.md").read_text(encoding="utf-8").strip()
    return Instructions(version=version, text=text)
