"""What a file is and what the agent sees of it (tasks 4.3 and 4.4)."""

import io
import zipfile

import docx
import pypdf
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from PIL import Image

from melio.kernel.errors import ValidationFailedError
from melio.modules.files.application.uploads import check_upload
from melio.modules.files.domain.file import (
    MAX_FILE_SIZE,
    MAX_PDF_PAGES,
    MAX_TEXT_LENGTH,
    FileType,
    Prepared,
    Problem,
    ReadAs,
    tidy_name,
)
from melio.modules.files.infrastructure import contents
from melio.modules.files.infrastructure.contents import COPY_SIDE, detect_type, prepare
from tests.files import image, pdf, word


@pytest.mark.parametrize(
    ("content", "name", "expected"),
    [
        (image("PNG"), "a.png", FileType.PNG),
        (image("JPEG"), "a.jpg", FileType.JPG),
        (image("WEBP"), "a.webp", FileType.WEBP),
        (pdf("Hola"), "a.pdf", FileType.PDF),
        (word("Hola"), "a.docx", FileType.DOCX),
        ("Croquetas de jamón".encode(), "a.txt", FileType.TXT),
        ("Croquetas de jamón".encode("cp1252"), "a.txt", FileType.TXT),
        ("Croquetas de jamón".encode("utf-16"), "a.txt", FileType.TXT),
        (b"# Recipe", "a.md", FileType.MD),
        (image("PNG"), "menu.pdf", FileType.PNG),  # the name is wrong, not the file
        (pdf("Hola"), "no ending", FileType.PDF),
    ],
)
def test_the_type_comes_from_the_content(content: bytes, name: str, expected: FileType) -> None:
    upload = check_upload(name, content, rights_confirmed=True)
    assert upload.type is expected
    assert upload.prepared.problem is None


def zipped(name: str) -> bytes:
    saved = io.BytesIO()
    with zipfile.ZipFile(saved, "w") as parts:
        parts.writestr(name, "x")
    return saved.getvalue()


@pytest.mark.parametrize(
    "content",
    [
        b"MZ\x90\x00\x03\x00\x00\x00program",  # Windows
        b"\x7fELF\x02\x01\x01\x00program",  # Linux
        zipped("run.exe"),
        zipped("xl/workbook.xml"),
        b"GIF89a\x01\x00\x01\x00",
        rb"{\rtf1\ansi\f0\fs24 Croquetas de jam\'f3n\par 1 l de leche}",
    ],
)
def test_other_types_are_refused_whatever_their_name(content: bytes) -> None:
    for name in ("recipe.pdf", "recipe.docx", "recipe.txt"):
        with pytest.raises(ValidationFailedError) as caught:
            check_upload(name, content, rights_confirmed=True)
        assert caught.value.code == "file_type_not_accepted"


def test_size_and_rights() -> None:
    def code(content: bytes, *, rights: bool = True) -> str:
        with pytest.raises(ValidationFailedError) as caught:
            check_upload("a.txt", content, rights_confirmed=rights)
        return caught.value.code

    assert code(b"a" * (11 * 1024 * 1024)) == "file_too_large"
    assert code(b"a" * (MAX_FILE_SIZE + 1)) == "file_too_large"
    assert code(b"") == "file_empty"
    assert code(b"Hola", rights=False) == "rights_not_confirmed"
    check_upload("a.txt", b"a" * MAX_FILE_SIZE, rights_confirmed=True)


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP"])
def test_an_image_gets_a_smaller_copy(kind: str) -> None:
    big = image(kind, (4000, 1000))
    prepared = prepare(detect_type(big, "a"), big)
    assert (prepared.read_as, prepared.text) == (ReadAs.IMAGE, None)
    assert prepared.smaller_copy is not None
    with Image.open(io.BytesIO(prepared.smaller_copy)) as copy:
        assert (copy.format, copy.size) == ("WEBP", (COPY_SIDE, COPY_SIDE // 4))


def test_a_copy_is_upright_keeps_transparency_and_drops_private_data() -> None:
    photo = Image.new("RGB", (40, 20))
    exif = photo.getexif()
    exif[0x0112] = 6  # taken with the phone on its side
    exif[0x010E] = "Taken at home"
    saved = io.BytesIO()
    photo.save(saved, "JPEG", exif=exif)
    copy = prepare(FileType.JPG, saved.getvalue()).smaller_copy
    assert copy is not None
    with Image.open(io.BytesIO(copy)) as seen:
        assert seen.size == (20, 40)
        assert dict(seen.getexif()) == {}

    logo = io.BytesIO()
    Image.new("RGBA", (40, 20), (255, 0, 0, 0)).save(logo, "PNG")
    copy = prepare(FileType.PNG, logo.getvalue()).smaller_copy
    assert copy is not None
    with Image.open(io.BytesIO(copy)) as seen:
        assert seen.convert("RGBA").getpixel((5, 5))[3] == 0  # type: ignore[index]


def test_a_scan_with_many_grays_does_not_turn_white() -> None:
    scan = io.BytesIO()
    Image.new("I;16", (40, 30), 25_600).save(scan, "PNG")
    copy = prepare(FileType.PNG, scan.getvalue()).smaller_copy
    assert copy is not None
    with Image.open(io.BytesIO(copy)) as seen:
        gray = seen.convert("L").getpixel((5, 5))
    assert isinstance(gray, int)
    assert abs(gray - 100) < 5


def test_an_enormous_image_is_not_opened(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contents, "MAX_PIXELS", 100)
    assert prepare(FileType.PNG, image()) == Prepared(problem=Problem.TOO_LARGE)


def test_a_word_file_in_reading_order() -> None:
    content = word("Croquetas", "Para 4", table=[["Harina", "100 g"], ["Leche", "1 l"]])
    assert prepare(FileType.DOCX, content) == Prepared(
        read_as=ReadAs.TEXT,
        text="Croquetas\nPara 4\nHarina | 100 g\nLeche | 1 l\nAfter the table",
    )


def test_no_text_of_a_word_file_is_lost() -> None:
    box = "<w:txbxContent><w:p><w:r><w:t>In a box</w:t></w:r></w:p></w:txbxContent>"
    mc = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    blocks = [
        "<w:sdt {0}><w:sdtContent><w:p><w:r><w:t>In a field</w:t></w:r></w:p></w:sdtContent>"
        "</w:sdt>",
        '<w:p {0}><w:r><w:t>1 l </w:t></w:r><w:del w:id="1" w:author="a"><w:r><w:delText>of water'
        '</w:delText></w:r></w:del><w:ins w:id="2" w:author="a"><w:r><w:t>of milk</w:t></w:r>'
        "</w:ins></w:p>",
        f"<w:p {{0}} {mc}><w:r><mc:AlternateContent><mc:Choice>{box}</mc:Choice><mc:Fallback>{box}"
        "</mc:Fallback></mc:AlternateContent></w:r></w:p>",
    ]
    document = docx.Document()
    for number, block in enumerate(blocks):
        document.element.body.insert(number, parse_xml(block.format(nsdecls("w"))))
    saved = io.BytesIO()
    document.save(saved)
    text = prepare(FileType.DOCX, saved.getvalue()).text
    assert text == "In a field\n1 l of milk\n\nIn a box"


def test_a_word_file_that_grows_too_much(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contents, "MAX_UNZIPPED", 1000)
    assert prepare(FileType.DOCX, word("Hola")) == Prepared(problem=Problem.TOO_LARGE)


def test_text_is_kept_word_for_word() -> None:
    text = "# Croquetas\r\n\r\n  - 1 l de leche\n\tñ, ç, 100 €\n"
    for content in (text.encode(), text.encode("utf-8-sig"), text.encode("utf-16")):
        assert prepare(FileType.MD, content) == Prepared(read_as=ReadAs.TEXT, text=text)


def test_long_text_is_cut_and_says_so() -> None:
    exact = prepare(FileType.TXT, b"a" * MAX_TEXT_LENGTH)
    assert (len(exact.text or ""), exact.text_is_cut) == (MAX_TEXT_LENGTH, False)
    long = prepare(FileType.TXT, b"a" * (MAX_TEXT_LENGTH + 1))
    assert (len(long.text or ""), long.text_is_cut) == (MAX_TEXT_LENGTH, True)
    in_word = prepare(FileType.DOCX, word("a" * MAX_TEXT_LENGTH, "b"))
    assert (len(in_word.text or ""), in_word.text_is_cut) == (MAX_TEXT_LENGTH, True)


def test_a_pdf_stays_as_it_is_and_its_text_is_known() -> None:
    prepared = prepare(FileType.PDF, pdf("Croquetas de jamón\n1 l de leche", "Página 2"))
    assert prepared == Prepared(
        read_as=ReadAs.PDF, text="Croquetas de jamón\n1 l de leche\nPágina 2"
    )
    # A scanned one has no text, but its pages can be seen.
    assert prepare(FileType.PDF, pdf("")) == Prepared(read_as=ReadAs.PDF)


def test_a_pdf_whose_text_cannot_be_read_is_still_seen(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: pypdf.PageObject) -> str:
        raise KeyError("/Font")

    monkeypatch.setattr(pypdf.PageObject, "extract_text", fail)
    assert prepare(FileType.PDF, pdf("Hola")) == Prepared(read_as=ReadAs.PDF)


def test_a_long_pdf_is_read_as_text() -> None:
    pages = [f"Page {n}" for n in range(1, MAX_PDF_PAGES + 2)]
    assert prepare(FileType.PDF, pdf(*pages[:-1])).read_as is ReadAs.PDF
    assert prepare(FileType.PDF, pdf(*pages)) == Prepared(
        read_as=ReadAs.TEXT, text="\n".join(pages)
    )
    assert prepare(FileType.PDF, pdf(*[""] * len(pages))) == Prepared(problem=Problem.TOO_LARGE)


def test_a_pdf_with_a_password() -> None:
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf("Hola")))
    writer.encrypt("secret", algorithm="RC4-128")
    saved = io.BytesIO()
    writer.write(saved)
    assert prepare(FileType.PDF, saved.getvalue()) == Prepared(problem=Problem.PROTECTED)


@pytest.mark.parametrize(
    ("content", "file_type"),
    [
        (word("Hola")[:-200], FileType.DOCX),  # cut short, as in a broken download
        (word("Hola").replace(b"word/document.xml", b"word/d0cument.xml", 1), FileType.DOCX),
        (image("PNG", (300, 300))[:60], FileType.PNG),
        (image("JPEG", (300, 300))[:200], FileType.JPG),
        (image("WEBP", (300, 300))[:30], FileType.WEBP),
        (b"%PDF-1.4\nnothing else", FileType.PDF),
    ],
)
def test_damaged_files_are_marked(content: bytes, file_type: FileType) -> None:
    upload = check_upload("a", content, rights_confirmed=True)
    assert (upload.type, upload.prepared) == (file_type, Prepared(problem=Problem.DAMAGED))


def test_files_without_text() -> None:
    assert prepare(FileType.DOCX, word("  ")) == Prepared(problem=Problem.NO_TEXT)
    assert prepare(FileType.TXT, b" \n ") == Prepared(problem=Problem.NO_TEXT)


@pytest.mark.parametrize(
    ("name", "tidy"),
    [
        ("receta de la abuela.pdf", "receta de la abuela.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\ana\\menu.docx", "menu.docx"),
        ("menu\n\x00 1.pdf", "menu 1.pdf"),
        ("", "file"),
        ("a" * 300 + ".pdf", "a" * 146 + ".pdf"),
    ],
)
def test_names(name: str, tidy: str) -> None:
    assert tidy_name(name) == tidy
