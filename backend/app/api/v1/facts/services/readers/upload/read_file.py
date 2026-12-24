"""
File:    app/api/v1/facts/services/readers/upload/read_file.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Opens a CSV or Excel file safely and returns its rows. It does not look at what the values
         mean.
Moved:   from app/facts/upload/read_file.py. Only the imports changed.
"""
import csv
import io
import zipfile
from dataclasses import dataclass
from itertools import islice

from openpyxl import load_workbook

from app.api.v1.facts.services.readers.upload.columns import Column
from app.api.v1.facts.services.readers.upload.problems import BadFile

MOST_BYTES = 5 * 1024 * 1024
MOST_ROWS = 5000
MOST_UNPACKED = 60 * 1024 * 1024  # a small Excel file can hide a huge one


@dataclass(frozen=True)
class Row:
    number: int
    values: dict[str, object]


def read_rows(name: str, data: bytes, columns: tuple[Column, ...]) -> list[Row]:
    if not data:
        raise BadFile("The file is empty.")
    if len(data) > MOST_BYTES:
        raise BadFile("The file is larger than 5 MB. Split it into smaller files.")
    ending = name.lower().rsplit(".", 1)[-1]
    if ending == "csv":
        table = _csv(data)
    elif ending == "xlsx":
        table = _excel(data)
    else:
        raise BadFile("CLEM reads .csv and .xlsx files. Save your file as one of these.")
    names = _column_names(table[0] if table else [], columns)
    rows = [Row(number, dict(zip(names, line, strict=False)) | {"": line[len(names):]})
            for number, line in enumerate(table[1:], start=2) if any(_filled(v) for v in line)]
    if not rows:
        raise BadFile("The file has column names but no rows.")
    if len(rows) > MOST_ROWS:
        raise BadFile(f"The file has more than {MOST_ROWS:,} rows. Split it into smaller files.")
    return rows


def _filled(value: object) -> bool:
    return value is not None and str(value).strip() != ""


def _csv(data: bytes) -> list[list]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadFile("CLEM cannot read the letters in this file. In Excel, save it as \"CSV UTF-8\".") from None
    if "\0" in text:
        raise BadFile("This is not a text file. Save it again as CSV.")
    first = text.split("\n", 1)[0]
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True,
                            delimiter=";" if first.count(";") > first.count(",") else ",")
        return list(islice(reader, MOST_ROWS * 2))
    except csv.Error:
        raise BadFile("A quotation mark in this CSV file is not closed. Save the file again from Excel.") from None


def _excel(data: bytes) -> list[list]:
    """Formulas are read as text, so they are never calculated and can be refused."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            if sum(part.file_size for part in packed.infolist()) > MOST_UNPACKED:
                raise BadFile("This Excel file is too large when it is opened. Split it into smaller files.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
        sheet = book.worksheets[0]
        return [list(line) for line in islice(sheet.iter_rows(values_only=True, max_col=40), MOST_ROWS * 2)]
    except BadFile:
        raise
    except Exception:  # a damaged file can fail in many ways, and all of them mean the same to a person
        raise BadFile("CLEM cannot open this Excel file. Open it in Excel and save it again as .xlsx.") from None


def _column_names(line: list, columns: tuple[Column, ...]) -> list[str]:
    names = [str(v or "").strip().lower() for v in line]
    while names and not names[-1]:
        names.pop()
    known = [c.name for c in columns]
    missing = [c.name for c in columns if c.required and c.name not in names]
    extra = [n or "(no name)" for n in names if n not in known]
    twice = sorted({n for n in names if n in known and names.count(n) > 1})
    for problem, found in (("These columns are missing", missing), ("CLEM does not know these columns", extra),
                           ("These columns are there twice", twice)):
        if found:
            raise BadFile(f"{problem}: {', '.join(found)[:200]}. Row 1 must have the names from the sample file.")
    return names
