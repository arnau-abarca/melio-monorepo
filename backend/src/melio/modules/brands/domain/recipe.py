"""The creator's recipes (task 4.8, FR-14). They belong to the creator."""

import re
import unicodedata
from bisect import bisect_left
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

    Spaces, line breaks, capital letters, accents and the style of quotes and dashes do not
    matter when looking for the words, because those of a PDF are not always what they seem to
    be. Nothing if they are not there. If they are there more than once, it is refused: the wrong
    place would cut the recipe, for good.
    """
    searchable = _Searchable(source)
    start, end = 0, len(source)
    if starts_with is not None:
        first = searchable.only_match(starts_with, "starts_with", 0)
        if first is None:
            return None
        start = first[0]
    if ends_with is not None:
        last = searchable.only_match(ends_with, "ends_with", start)
        if last is None:
            return None
        end = last[1]
    return source[start:end]


_SAME_SIGN = str.maketrans("‘’´“”‐‑–—", "'''\"\"----")  # noqa: RUF001


def _simplified(character: str) -> str:
    """Such as "e" for "É" and "fi" for the single character that many PDFs have instead."""
    parts = unicodedata.normalize("NFKD", character.translate(_SAME_SIGN)).casefold()
    return "".join(part for part in parts if not unicodedata.combining(part))


class _Searchable:
    """A text without the differences that do not matter, and where each part of it was."""

    def __init__(self, source: str) -> None:
        self._source = source
        found = [(part, i) for i, c in enumerate(source) for part in _simplified(c)]
        self._text = "".join(part for part, _ in found)
        self._places = [i for _, i in found]

    def only_match(self, words: str, field: str, start: int) -> tuple[int, int] | None:
        """Where the words start and end in the source."""
        simplified = ["".join(map(_simplified, word)) for word in words.split()]
        pattern = re.compile(r"\s*".join(map(re.escape, simplified)))
        found = pattern.search(self._text, bisect_left(self._places, start))
        if found is None or not found.group():
            return None
        if pattern.search(self._text, found.end()) is not None:
            raise invalid(
                "recipe_text_repeated",
                f"These words are there more than once. Copy more of the recipe in {field}",
                field,
            )
        end = self._places[found.end() - 1] + 1
        while end < len(self._source) and unicodedata.combining(self._source[end]):
            end += 1  # an accent that is a character of its own
        return self._places[found.start()], end
