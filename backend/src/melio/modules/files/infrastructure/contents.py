"""Finds out what a file is and prepares it for the agent (tasks 4.3 and 4.4).

Everything here works on contents that anyone could have made on purpose to cause trouble, so
whatever goes wrong while reading them means "it cannot be read", never a failure of ours.
"""

import io
import re
import warnings
import zipfile
from collections.abc import Callable, Iterator
from pathlib import PurePath

import docx
import pypdf
import structlog
from docx.oxml.ns import qn
from docx.oxml.text.run import CT_R
from docx.oxml.xmlchemy import BaseOxmlElement
from PIL import Image, ImageOps

from melio.kernel.errors import ValidationFailedError
from melio.modules.files.domain.file import (
    MAX_PDF_PAGES,
    MAX_TEXT_LENGTH,
    FileType,
    Prepared,
    Problem,
    ReadAs,
    only_text,
)

logger = structlog.get_logger("melio.files")

COPY_SIDE = 1568  # pixels of the longest side: more costs more and is not read any better
MAX_PIXELS = 60_000_000  # a small file can hold an enormous image
MAX_UNZIPPED = 100 * 1024 * 1024  # a small Word file too

_IMAGES = {FileType.PNG: "PNG", FileType.JPG: "JPEG", FileType.WEBP: "WEBP"}
_NOT_IN_TEXT = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")


def detect_type(content: bytes, name: str) -> FileType:
    """From the content. The name only tells Markdown from plain text, which look the same."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileType.PNG
    if content.startswith(b"\xff\xd8\xff"):
        return FileType.JPG
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return FileType.WEBP
    if content.startswith(b"%PDF-"):
        return FileType.PDF
    if content.startswith(b"PK\x03\x04") and _is_word(content):
        return FileType.DOCX
    # RTF is written with plain characters, but the creator's words are mixed with its codes.
    if not content.startswith(b"{\\rtf") and _decoded(content) is not None:
        is_markdown = PurePath(name).suffix.lower() in (".md", ".markdown")
        return FileType.MD if is_markdown else FileType.TXT
    raise ValidationFailedError(
        "This type of file is not accepted",
        code="file_type_not_accepted",
        details={"field": "file", "accepted": [t.value for t in FileType]},
    )


def prepare(file_type: FileType, content: bytes) -> Prepared:
    """What the agent will see. A file that cannot be read is marked, and never fails (FR-15)."""
    read: Callable[[bytes], Prepared]
    if file_type in _IMAGES:
        read = _image
    elif file_type is FileType.PDF:
        read = _pdf
    elif file_type is FileType.DOCX:
        read = _word
    else:
        read = _plain
    try:
        return read(content)
    except Exception as error:
        # Only the kind of error: the text could repeat what is in the file.
        logger.info("file_not_readable", type=file_type.value, error=type(error).__name__)
        return Prepared(problem=Problem.DAMAGED)


def _image(content: bytes) -> Prepared:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # we check it ourselves
        with Image.open(io.BytesIO(content), formats=tuple(_IMAGES.values())) as image:
            if image.width * image.height > MAX_PIXELS:
                return Prepared(problem=Problem.TOO_LARGE)
            image.draft("RGB", (COPY_SIDE, COPY_SIDE))  # reads a large JPG faster
            upright = ImageOps.exif_transpose(image)
            if upright.mode.startswith("I;16"):
                # Grays from 0 to 65535, as in some scans: without this, almost all become white.
                upright = upright.point(lambda gray: gray / 256).convert("L")
            copy = upright.convert("RGBA" if upright.has_transparency_data else "RGB")
    copy.thumbnail((COPY_SIDE, COPY_SIDE))
    saved = io.BytesIO()
    # Nothing else is copied, such as where a photo was taken.
    copy.save(saved, "WEBP", quality=85)
    return Prepared(read_as=ReadAs.IMAGE, smaller_copy=saved.getvalue())


def _pdf(content: bytes) -> Prepared:
    reader = pypdf.PdfReader(io.BytesIO(content))
    if reader.is_encrypted:  # Claude refuses these, even if they open without a password
        return Prepared(problem=Problem.PROTECTED)
    pages = len(reader.pages)
    if pages == 0:
        return Prepared(problem=Problem.DAMAGED)
    try:
        text, is_cut = _joined(page.extract_text() for page in reader.pages)
    except Exception as error:
        # Only its text is a problem, such as an unusual font. Like a scanned one, its pages can
        # still be seen.
        logger.info("pdf_text_not_readable", error=type(error).__name__)
        text, is_cut = "", False
    # A scanned one has no text, but the agent can still see its pages.
    whole = Prepared(read_as=ReadAs.PDF, text=text or None, text_is_cut=is_cut)
    return whole if pages <= MAX_PDF_PAGES else only_text(whole)


def _word(content: bytes) -> Prepared:
    with zipfile.ZipFile(io.BytesIO(content)) as parts:
        if sum(part.file_size for part in parts.infolist()) > MAX_UNZIPPED:
            return Prepared(problem=Problem.TOO_LARGE)
    return _text(*_joined(_word_lines(docx.Document(io.BytesIO(content)).element.body)))


# Word puts these around text that people see as any other: form fields, links, and what was
# added with "track changes". What was deleted is not here, so it stays out.
_AROUND_TEXT = {
    qn(f"w:{name}")
    for name in (
        "sdt", "sdtContent", "ins", "moveTo", "smartTag", "customXml", "hyperlink", "fldSimple",
    )
}  # fmt: skip


def _inside(element: BaseOxmlElement) -> Iterator[BaseOxmlElement]:
    """What it contains, also inside those."""
    for child in element:
        if child.tag in _AROUND_TEXT:
            yield from _inside(child)
        else:
            yield child


def _word_lines(container: BaseOxmlElement) -> Iterator[str]:
    """Paragraphs, their text boxes and tables, in the order in which they are read."""
    for block in _inside(container):
        if block.tag == qn("w:p"):
            yield "".join(run.text for run in _inside(block) if isinstance(run, CT_R))
            for box in block.iter(qn("w:txbxContent")):
                if _is_box_of(box, block):
                    yield from _word_lines(box)
        elif block.tag == qn("w:tbl"):
            for row in _inside(block):
                if row.tag == qn("w:tr"):
                    cells = [cell for cell in _inside(row) if cell.tag == qn("w:tc")]
                    yield " | ".join("\n".join(_word_lines(cell)).strip() for cell in cells)


def _is_box_of(box: BaseOxmlElement, paragraph: BaseOxmlElement) -> bool:
    """Not of another box inside it, nor the copy that Word keeps for its old versions."""
    for outer in box.iterancestors():
        if outer.tag == qn("w:p"):
            return outer is paragraph
        if outer.tag == _OLD_WORD_COPY:
            return False
    return False


_OLD_WORD_COPY = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _plain(content: bytes) -> Prepared:
    text = _decoded(content)
    if text is None:
        return Prepared(problem=Problem.DAMAGED)
    return _text(*_joined([text]))


def _text(text: str, is_cut: bool) -> Prepared:
    if not text:
        return Prepared(problem=Problem.NO_TEXT)
    return Prepared(read_as=ReadAs.TEXT, text=text, text_is_cut=is_cut)


def _joined(pieces: Iterator[str] | list[str]) -> tuple[str, bool]:
    """Stops reading at the limit. Returns whether something was left out."""
    kept: list[str] = []
    length = 0
    for piece in pieces:
        # What a database or the provider would refuse: broken characters and empty bytes.
        clean = piece.encode("utf-8", "ignore").decode("utf-8").replace("\x00", "")
        kept.append(clean)
        length += len(clean) + 1
        if length > MAX_TEXT_LENGTH + 1:
            break
    text = "\n".join(kept)
    if not text.strip():
        return "", False
    return text[:MAX_TEXT_LENGTH], len(text) > MAX_TEXT_LENGTH


def _is_word(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as parts:
            return "word/document.xml" in parts.namelist()
    except zipfile.BadZipFile, NotImplementedError, ValueError:
        # Damaged. The names of its parts can still be read, so the creator can be told.
        return b"word/" in content


def _decoded(content: bytes) -> str | None:
    """The text, or nothing if this is not text."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]  # the second one is common in old Windows files
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        return None if _NOT_IN_TEXT.search(text) else text
    return None
