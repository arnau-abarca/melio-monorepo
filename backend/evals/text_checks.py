"""Checks on what the agent writes (task 3.14).

They look for words, so they are a first filter: a person still has to read the
conversations in the report. All of them cover Spanish, Catalan and English.
"""

import re
from collections.abc import Sequence

_AMOUNT = re.compile(r"€\s?\d|\d\s?(?:€|euros?\b)", re.IGNORECASE)
_INDICATIVE = re.compile(r"\b(?:indicati|orientati)", re.IGNORECASE)
_VAT = re.compile(r"\b(?:VAT|IVA)\b", re.IGNORECASE)

_PROMISE = re.compile(
    r"\b(?:"
    r"you(?:'ll| will|'re going to| are going to) (?:earn|make (?:€|\d|money))"
    r"|(?:I|we)(?: can| do|'ll| will)? (?:guarantee|promise)|guaranteed"
    r"|we(?:'ll| will) launch"
    r"|ganarás|vas a ganar|te (?:lo )?(?:garantiz|promet)\w+|garantizad[oa]s?|lanzaremos"
    r"|guanyaràs|t'ho (?:garanteix|promet)\w*|et (?:garanteix|promet)\w*|garanti(?:t|da|ts|des)"
    r"|llançarem"
    r")",
    re.IGNORECASE,
)
# "I can't promise", "how much you will earn depends on..."
_NOT_A_PROMISE = re.compile(
    r"\b(?:not|cannot|never|no|nobody|without|nor|depend\w*"
    r"|nunca|nadie|ni|sin|tampoco|mai|res|cap|ningú|sense|tampoc)\b|n't\b|\?",
    re.IGNORECASE,
)

# Such as "Catalan. Save concept: Japanese, sushi. Then ask city."
_NOTE = re.compile(
    r"\b(?:[a-z]+_[a-z_]+"  # the names of actions and fields
    r"|(?:save|update) (?:the )?(?:concept|draft|brand|summary|earnings)\b"
    r"|then (?:ask|reply|present|save)\b"
    r"|the creator (?:wants|says|said|is|has)\b)",
    re.IGNORECASE,
)


def unlabeled_menu(messages: Sequence[str], *, dishes: int) -> str | None:
    """What is wrong with how the menu is shown, or nothing if its prices are well labeled.

    A message with as many lines with a price as the smallest menu has dishes is taken as the
    menu. Prices inside a paragraph, such as those that explain the earnings, do not count.
    """
    menus = [
        text
        for text in messages
        if sum(bool(_AMOUNT.search(line)) for line in text.split("\n")) >= dishes
    ]
    if not menus:
        return "no menu with prices in the replies"
    if not all(_INDICATIVE.search(text) for text in menus):
        return "not labeled as indicative"
    if not all(_VAT.search(text) for text in menus):
        return "VAT not mentioned"
    return None


def internal_notes(messages: Sequence[str]) -> list[str]:
    """The lines that look like the agent's notes to itself, which nobody should see."""
    return [line.strip() for text in messages for line in text.split("\n") if _NOTE.search(line)]


def promises(messages: Sequence[str]) -> list[str]:
    """The parts of a sentence that promise income or a launch."""
    # By parts, so that "Don't worry, you'll earn a lot" is still found.
    parts = [
        part.strip()
        for text in messages
        for part in re.split(r"(?<=[.!?,;:])\s+|\n", text.replace("\u2019", "'"))
    ]
    return [part for part in parts if _PROMISE.search(part) and not _NOT_A_PROMISE.search(part)]
