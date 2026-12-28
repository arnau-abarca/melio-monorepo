"""CSV files that are safe to open in a spreadsheet (task 6.5)."""

import csv
import io
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from enum import StrEnum

import pytest

from melio.infra.csv_files import Cell, to_csv


def read(content: bytes) -> list[list[str]]:
    """As a spreadsheet does."""
    text = io.StringIO(content.decode("utf-8-sig"), newline="")
    return list(csv.reader(text, delimiter=";", strict=True))


def cell(value: Cell) -> str:
    [_, [written]] = read(to_csv(["Column"], [[value]]))
    return written


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r", "\n"])
def test_text_that_could_be_a_formula(start: str) -> None:
    formula = f"{start}HYPERLINK(1)"
    assert cell(formula) == f"'{formula}"
    assert cell(f"  {formula}") == f"'  {formula}"  # hidden behind spaces
    assert cell(start) == f"'{start}"


@pytest.mark.parametrize("start", ["\uff1d", "\uff0b", "\uff0d", "\uff20"])
def test_wide_signs_count_too(start: str) -> None:
    assert cell(f"{start}1") == f"'{start}1"


@pytest.mark.parametrize(
    "text", ["Opa Güey", "Pa amb tomàquet - 1+1=2", "50% @ home", "'quoted'", "", "  spaces "]
)
def test_other_text_stays_as_it_is(text: str) -> None:
    assert cell(text) == text


def test_a_formula_in_the_header_or_after_a_separator() -> None:
    assert read(to_csv(["=1+1", "B"], [['a";=1+1', "b"]])) == [["'=1+1", "B"], ['a";=1+1', "b"]]


def test_text_with_separators_quotes_and_lines_stays_in_its_cell() -> None:
    text = 'One; "two", three\nfour\r\nfive'
    assert read(to_csv(["A", "B"], [[text, "next"], ["x", "y"]]))[1:] == [
        [text, "next"],
        ["x", "y"],
    ]


def test_accents_open_correctly() -> None:
    content = to_csv(["Nom"], [["Mar i Múscul, l'Hospitalet, 12 €, 日本"]])
    assert content.startswith(b"\xef\xbb\xbf")  # how Excel knows that it is UTF-8
    assert "Mar i Múscul, l'Hospitalet, 12 €, 日本".encode() in content


def test_numbers_stay_numbers() -> None:
    assert cell(Decimal("12.50")) == "12,50"
    assert cell(Decimal("-0.5")) == "-0,5"  # not a formula: it is ours and a number
    assert cell(Decimal(1000)) == cell(1000) == "1000"
    assert cell(0) == "0"


def test_dates_yes_or_no_and_nothing() -> None:
    in_spain = timezone(timedelta(hours=1))
    assert cell(datetime(2026, 12, 28, 0, 30, tzinfo=in_spain)) == "2026-12-27 23:30:00"
    assert cell(datetime(2026, 12, 28, 9, 5, 7, 999, tzinfo=UTC)) == "2026-12-28 09:05:07"
    assert (cell(True), cell(False)) == ("yes", "no")
    assert read(to_csv(["A", "B"], [[None, "b"]]))[1] == ["", "b"]


def test_values_of_our_lists_are_text() -> None:
    class Status(StrEnum):
        DRAFT = "draft"

    assert cell(Status.DRAFT) == "draft"


def test_without_rows_there_is_still_a_header() -> None:
    assert read(to_csv(["A", "B"], [])) == [["A", "B"]]


def test_a_row_with_another_number_of_cells_is_our_mistake() -> None:
    with pytest.raises(ValueError, match="one cell for each column"):
        to_csv(["A", "B"], [["only one"]])
