"""Identity, strategy and production of a brand (task 3.1, FR-16 and FR-17).

An empty field is not known yet. In an update it means "nothing new".
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from enum import StrEnum
from functools import partial
from typing import Any

from melio.modules.brands.domain.catalog import Choice, Equipment
from melio.modules.brands.domain.checks import checked_list, checked_text, invalid


@dataclass(frozen=True, slots=True)
class Detail[T]:
    """A value and where it comes from: an estimate is what the agent worked out or proposed,
    and the rest is what the creator said (spec, section 5)."""

    value: T
    is_estimate: bool


def check_detail[T](
    owner: object, field: str, detail: Detail[T] | None, check: Callable[[T], T]
) -> None:
    """Replaces a field of a frozen record with its checked value."""
    if detail is not None:
        object.__setattr__(owner, field, replace(detail, value=check(detail.value)))


def known_details(*records: Any) -> dict[str, Detail[Any]]:
    """The values that can be estimates, by field name and without the empty ones."""
    values = {f.name: getattr(record, f.name) for record in records for f in fields(record)}
    return {name: value for name, value in values.items() if isinstance(value, Detail)}


def merged[T](current: T, update: Any) -> T:
    """`current` with what `update` brings. Empty means "nothing new", so it stays as it was.

    What the creator said stays theirs if the agent sends the same value again as an estimate.
    """
    changes = {}
    for field in fields(update):
        old, new = getattr(current, field.name), getattr(update, field.name)
        if new is not None and old != replace(new, is_estimate=False):
            changes[field.name] = new
    return replace(current, **changes)  # type: ignore[type-var]


@dataclass(frozen=True, slots=True)
class Color:
    hex: str  # such as #FF6600
    name: str | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", self.hex):
            raise invalid("invalid_color", "A color is written like #FF6600", "colors")
        object.__setattr__(self, "hex", self.hex.upper())
        if self.name is not None:
            object.__setattr__(self, "name", checked_text(self.name, "colors", limit=50))


def _checked_colors(colors: tuple[Color, ...]) -> tuple[Color, ...]:
    unique = tuple({color.hex: color for color in colors}.values())
    if not 1 <= len(unique) <= 6:
        raise invalid("wrong_number_of_colors", "A brand has 1 to 6 colors", "colors")
    return unique


@dataclass(frozen=True, slots=True, kw_only=True)
class Identity:
    name: Detail[str] | None = None
    story: Detail[str] | None = None
    tone_of_voice: Detail[str] | None = None
    colors: Detail[tuple[Color, ...]] | None = None
    typography: Detail[str] | None = None
    # In words, for the images of phase 5 (FR-16b). Neither is needed to accept or confirm.
    logo_idea: Detail[str] | None = None
    packaging_idea: Detail[str] | None = None

    def __post_init__(self) -> None:
        check_detail(self, "name", self.name, lambda v: checked_text(v, "name", limit=100))
        check_detail(
            self, "story", self.story,
            lambda v: checked_text(v, "story", limit=2000, paragraphs=True),
        )  # fmt: skip
        check_detail(
            self, "tone_of_voice", self.tone_of_voice,
            lambda v: checked_text(v, "tone_of_voice", limit=500),
        )  # fmt: skip
        check_detail(self, "colors", self.colors, _checked_colors)
        check_detail(
            self, "typography", self.typography,
            lambda v: checked_text(v, "typography", limit=500),
        )  # fmt: skip
        for field in ("logo_idea", "packaging_idea"):
            idea: Detail[str] | None = getattr(self, field)
            check_detail(self, field, idea, partial(checked_text, field=field, limit=1000))


@dataclass(frozen=True, slots=True, kw_only=True)
class Strategy:
    target_customer: Detail[str] | None = None
    positioning: Detail[str] | None = None
    value_proposition: Detail[str] | None = None

    def __post_init__(self) -> None:
        for field in ("target_customer", "positioning", "value_proposition"):
            detail: Detail[str] | None = getattr(self, field)
            check_detail(self, field, detail, partial(checked_text, field=field, limit=1000))


class ComplexityLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class Complexity:
    """How hard the menu is to produce. It always says why."""

    level: ComplexityLevel
    reason: str

    def __post_init__(self) -> None:
        reason = checked_text(self.reason, "complexity_reason", limit=500)
        object.__setattr__(self, "reason", reason)


def _checked_equipment(chosen: tuple[Choice[Equipment], ...]) -> tuple[Choice[Equipment], ...]:
    """Without repeats. Two different `other` can go together."""
    unique = {(c.value, (c.description or "").casefold()): c for c in chosen}
    if not unique:
        raise invalid("list_empty", "equipment is empty", "equipment")
    if len(unique) > 20:
        raise invalid("list_too_long", "equipment has at most 20 items", "equipment")
    return tuple(unique.values())


@dataclass(frozen=True, slots=True, kw_only=True)
class Production:
    """What a kitchen needs. The agent works it out, and never asks the creator (FR-17)."""

    equipment: Detail[tuple[Choice[Equipment], ...]] | None = None
    techniques: Detail[tuple[str, ...]] | None = None
    complexity: Detail[Complexity] | None = None

    def __post_init__(self) -> None:
        check_detail(self, "equipment", self.equipment, _checked_equipment)
        check_detail(
            self, "techniques", self.techniques,
            lambda v: checked_list(v, "techniques", limit=20),
        )  # fmt: skip
