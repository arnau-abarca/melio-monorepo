"""City names and markets (task 1.8, choice C3).

Any city is accepted, and its specific name is always kept: exactly as the creator
wrote it, and under a standard name so different spellings count as one city.
The market is only an extra label worked out from the standard name.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from melio.kernel.errors import ValidationFailedError


class Market(StrEnum):
    BARCELONA = "barcelona"
    MADRID = "madrid"
    OTHER = "other"


_MARKETS = {"Barcelona": Market.BARCELONA, "Madrid": Market.MADRID}

# Standard name -> other ways of writing it. Case, accents and spacing are already
# ignored. Cities not listed here keep their own name, tidied up.
_ALIASES: dict[str, tuple[str, ...]] = {
    "Barcelona": ("bcn", "barna", "barcelona city", "barcelona ciudad", "barcelona ciutat"),
    "Madrid": ("mad", "madriz", "madrid city", "madrid ciudad", "madrid capital"),
    "Valencia": ("vlc",),
    "Sevilla": ("seville",),
    "Zaragoza": ("saragossa",),
    "Málaga": (),
    "Córdoba": (),
    "Cádiz": (),
    "León": (),
    "Girona": ("gerona",),
    "Lleida": ("lerida",),
    "L'Hospitalet de Llobregat": ("l'hospitalet", "hospitalet", "hospitalet de llobregat"),
}

# Dropped after a comma: "Barcelona, Spain". Other endings stay, because
# "Barcelona, Venezuela" is a different city.
_SPAIN = {"spain", "espana", "espanya", "es", "catalunya", "cataluna", "catalonia"}

# Lower case inside a name: "Palma de Mallorca", "Sant Joan d'Alacant".
_SMALL_WORDS = {"de", "del", "d", "la", "las", "los", "les", "l", "i", "y"}


def _key(text: str) -> str:
    """Comparison form: no accents, no capitals."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


_STANDARD_BY_KEY = {
    _key(spelling): standard
    for standard, aliases in _ALIASES.items()
    for spelling in (standard, *aliases)
}


def _tidy(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    text = " ".join(text.split()).strip(" .,;")
    name, comma, ending = text.rpartition(",")
    return name.strip(" .,;") if comma and _key(ending.strip()) in _SPAIN else text


def _capitalize(name: str) -> str:
    def fix(match: re.Match[str]) -> str:
        word = match.group().lower()
        if match.start() > 0 and word in _SMALL_WORDS:
            return word
        return word[0].upper() + word[1:]

    return re.sub(r"[^\W\d_]+", fix, name)


@dataclass(frozen=True, slots=True)
class City:
    as_written: str
    standard: str

    @classmethod
    def from_text(cls, text: str) -> Self:
        name = _tidy(text)
        # The city reaches the AI, so an email or social account must never pass as one.
        # The value is not repeated in the error, for the same reason.
        if "@" in name or not any(c.isalpha() for c in name):
            raise ValidationFailedError(
                "A city name is required", code="invalid_city", details={"field": "city"}
            )
        standard = _STANDARD_BY_KEY.get(_key(name)) or _capitalize(name)
        return cls(as_written=text, standard=standard)

    @property
    def market(self) -> Market:
        return _MARKETS.get(self.standard, Market.OTHER)
