"""The creator's recipes (task 4.8, FR-14). They belong to the creator."""

import re
from dataclasses import dataclass
from uuid import UUID

from melio.modules.brands.domain.checks import checked_text, invalid

MAX_RECIPES = 20
MAX_RECIPE_LENGTH = 20_000  # characters, as in a message


@dataclass(frozen=True, slots=True, kw_only=True)
class RecipeSource:
    """Where the original comes from: a message or a file."""

    message_id: UUID | None = None
    file_id: UUID | None = None

    def __post_init__(self) -> None:
        if (self.message_id is None) is (self.file_id is None):
            raise ValueError("A recipe comes either from a message or from a file")


@dataclass(frozen=True, slots=True, kw_only=True)
class Recipe:
    id: UUID
    name: str
    # Word for word, line breaks included. Nothing in the code can change it.
    original_text: str
    # The agent copied it from an image, so only the file itself is really word for word.
    is_transcription: bool = False
    source: RecipeSource
    adapted_text: str | None = None  # for example, for delivery
    dish_id: UUID | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", checked_text(self.name, "name", limit=100))
        if not self.original_text.strip():
            raise invalid("text_empty", "The recipe is empty", "original_text")
        if len(self.original_text) > MAX_RECIPE_LENGTH:
            raise invalid(
                "text_too_long",
                f"A recipe has at most {MAX_RECIPE_LENGTH} characters. If the source has more "
                "than the recipe, say where the recipe starts and ends",
                "original_text",
            )
        if self.adapted_text is not None:
            adapted = checked_text(
                self.adapted_text, "adapted_text", limit=MAX_RECIPE_LENGTH, paragraphs=True
            )
            object.__setattr__(self, "adapted_text", adapted)


def excerpt(source: str, *, starts_with: str | None, ends_with: str | None) -> str | None:
    """The part of the source between these words, both included, exactly as it is there.

    Spaces, line breaks and capital letters do not matter when looking for the words, because
    those of a PDF are not always where they seem to be. Nothing if they are not there.
    """
    start, end = 0, len(source)
    if starts_with is not None:
        first = _words(starts_with).search(source)
        if first is None:
            return None
        start = first.start()
    if ends_with is not None:
        last = _words(ends_with).search(source, start)
        if last is None:
            return None
        end = last.end()
    return source[start:end]


def _words(text: str) -> re.Pattern[str]:
    return re.compile(r"\s*".join(map(re.escape, text.split())), re.IGNORECASE)
