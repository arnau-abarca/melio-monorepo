"""Small checks that the brand rules share."""

from dataclasses import fields, replace
from typing import Any

from melio.kernel.errors import ValidationFailedError


def invalid(code: str, message: str, field: str) -> ValidationFailedError:
    return ValidationFailedError(message, code=code, details={"field": field})


def checked_text(text: str, field: str, *, limit: int, paragraphs: bool = False) -> str:
    """Tidied, not empty and not too long."""
    tidy = text.strip() if paragraphs else " ".join(text.split())
    if not tidy:
        raise invalid("text_empty", f"{field} is empty", field)
    if len(tidy) > limit:
        raise invalid("text_too_long", f"{field} has at most {limit} characters", field)
    return tidy


def checked_list(items: tuple[str, ...], field: str, *, limit: int) -> tuple[str, ...]:
    """Short texts, tidied and without repeats, in the same order."""
    tidy = {
        text.casefold(): text for item in items if (text := checked_text(item, field, limit=100))
    }
    if not tidy:
        raise invalid("list_empty", f"{field} is empty", field)
    if len(tidy) > limit:
        raise invalid("list_too_long", f"{field} has at most {limit} items", field)
    return tuple(tidy.values())


def merged[T](current: T, update: Any) -> T:
    """`current` with what `update` brings. Empty means "nothing new", so it stays as it was."""
    new = {f.name: getattr(update, f.name) for f in fields(update)}
    changes = {name: value for name, value in new.items() if value is not None}
    return replace(current, **changes)  # type: ignore[type-var]
