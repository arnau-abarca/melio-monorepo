"""A creator's file, and the limits on the ones they attach (tasks 4.2, 4.3 and 5.8, FR-13)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import PurePath
from uuid import UUID

from melio.kernel.errors import ConflictError, ValidationFailedError

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_FILES = 10  # per conversation
MAX_NAME_LENGTH = 150

# What the agent can read. The whole conversation is sent in every turn, so what is not limited
# here would be paid for again and again, and could end up being refused by the provider.
MAX_TEXT_LENGTH = 50_000  # characters of one file
MAX_PDF_PAGES = 20  # longer ones are read as text only
MAX_PDF_SIZE_TOGETHER = 12 * 1024 * 1024  # all the PDFs of a conversation that are sent whole


class FileType(StrEnum):
    PNG = "png"
    JPG = "jpg"
    WEBP = "webp"
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    MD = "md"


class ReadAs(StrEnum):
    """How the agent sees the file."""

    IMAGE = "image"  # a smaller copy
    PDF = "pdf"  # as it is, with its pages
    TEXT = "text"


class Problem(StrEnum):
    """Why the agent cannot read a file."""

    DAMAGED = "damaged"
    PROTECTED = "protected"  # with a password
    TOO_LARGE = "too_large"
    NO_TEXT = "no_text"


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """What the agent will see: either how it reads the file or why it cannot."""

    read_as: ReadAs | None = None
    problem: Problem | None = None
    text: str | None = None  # also of a PDF, if it has any
    text_is_cut: bool = False
    smaller_copy: bytes | None = None  # only of an image

    def __post_init__(self) -> None:
        if (self.read_as is None) is (self.problem is None):
            raise ValueError("A file either can be read or has a problem")


@dataclass(frozen=True, slots=True, kw_only=True)
class CreatorFile:
    """It never changes once it is saved."""

    id: UUID
    creator_id: UUID
    conversation_id: UUID
    name: str  # as the creator called it. Never used as a path.
    type: FileType
    size: int  # in bytes
    location: str  # of the original, in the file storage
    copy_location: str | None = None  # of the smaller copy of an image
    read_as: ReadAs | None
    problem: Problem | None
    text: str | None
    text_is_cut: bool
    is_generated: bool = False  # Melio made it, so the creator did not attach it
    rights_confirmed_at: datetime | None  # only of an attached one
    created_at: datetime

    def __post_init__(self) -> None:
        if self.is_generated is (self.rights_confirmed_at is not None):
            raise ValueError("The rights are confirmed for attached files, and only for them")

    @property
    def can_be_read(self) -> bool:
        return self.problem is None


def check_rights(confirmed: bool) -> None:
    if not confirmed:
        raise ValidationFailedError(
            "Confirm that you have the rights to this file",
            code="rights_not_confirmed",
            details={"field": "rights_confirmed"},
        )


def check_size(size: int) -> None:
    if size == 0:
        raise ValidationFailedError(
            "The file is empty", code="file_empty", details={"field": "file"}
        )
    if size > MAX_FILE_SIZE:
        raise ValidationFailedError(
            "A file can have at most 10 MB",
            code="file_too_large",
            details={"field": "file", "max_bytes": MAX_FILE_SIZE},
        )


def check_room(files: Sequence[CreatorFile]) -> None:
    if len(files) >= MAX_FILES:
        raise ConflictError(
            f"A conversation can have at most {MAX_FILES} files",
            code="too_many_files",
            details={"max_files": MAX_FILES},
        )


def tidy_name(name: str) -> str:
    """Without folders or invisible characters, and not too long."""
    last = name.replace("\\", "/").rsplit("/", 1)[-1]
    tidy = " ".join("".join(c if c.isprintable() else " " for c in last).split()) or "file"
    if len(tidy) <= MAX_NAME_LENGTH:
        return tidy
    ending = PurePath(tidy).suffix[:10]
    return tidy[: MAX_NAME_LENGTH - len(ending)] + ending


def whole_or_text(prepared: Prepared, size: int, others: Sequence[CreatorFile]) -> Prepared:
    """A PDF that no longer fits with the others is read as text or, without text, not at all."""
    if prepared.read_as is not ReadAs.PDF:
        return prepared
    together = size + sum(file.size for file in others if file.read_as is ReadAs.PDF)
    return prepared if together <= MAX_PDF_SIZE_TOGETHER else only_text(prepared)


def only_text(prepared: Prepared) -> Prepared:
    if not prepared.text:
        return Prepared(problem=Problem.TOO_LARGE)
    return Prepared(read_as=ReadAs.TEXT, text=prepared.text, text_is_cut=prepared.text_is_cut)
