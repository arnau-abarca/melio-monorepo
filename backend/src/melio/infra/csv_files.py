"""CSV files that are safe to open in a spreadsheet (task 6.5).

They are written for Excel in Spanish or Catalan, which is what HQ uses: semicolons between
columns and commas for decimals. With commas and points, it puts a whole row in one column and
reads 12.50 as a date. Google Sheets and LibreOffice recognise the semicolons by themselves.

A program that separates with commas could still run part of a text, such as `Tacos,=1+1`, as a
formula. That is a known limit: preventing it would mean altering what creators write.
"""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import Response

type Cell = str | int | Decimal | datetime | None

# How a formula can start. The last four are the same signs as some Asian keyboards write them.
_SIGNS = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def to_csv(header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> bytes:
    """The whole file. Text that a spreadsheet could run as a formula gets an apostrophe in
    front, so it is shown as text."""
    file = io.StringIO(newline="")
    writer = csv.writer(file, delimiter=";")
    writer.writerow([_written(name) for name in header])
    for row in rows:
        if len(row) != len(header):
            raise ValueError("Every row needs one cell for each column")
        writer.writerow([_written(cell) for cell in row])
    # Excel only knows that it is UTF-8 by the mark that "utf-8-sig" puts first.
    return file.getvalue().encode("utf-8-sig")


CSV_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "A CSV file for a spreadsheet",
        "content": {"text/csv": {"schema": {"type": "string"}}},
    }
}


def csv_response(content: bytes, name: str) -> Response:
    """Downloaded with this name, which is ours: never text that somebody wrote."""
    return Response(
        content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _written(cell: Cell) -> str:
    match cell:
        case None:
            return ""
        case bool():
            return "yes" if cell else "no"
        case str():
            return _safe(cell)
        case datetime():
            return cell.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
        case Decimal():
            return f"{cell:f}".replace(".", ",")
        case int():
            return str(cell)


def _safe(text: str) -> str:
    # Some programs skip the spaces before a formula.
    rest = text.lstrip()
    spaces = text[: len(text) - len(rest)]
    risky = rest.startswith(_SIGNS) or any(c in spaces for c in "\t\r\n")
    return f"'{text}" if risky else text
