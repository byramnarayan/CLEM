"""Spec 1.6: reading numbers and files. No database is needed."""
import io
import zipfile
from decimal import Decimal

import pytest
from openpyxl import Workbook

from app.api.v1.facts.services.readers.upload import read_file
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.numbers import read_amount
from app.api.v1.facts.services.readers.upload.problems import BadFile

COLUMNS = KINDS["bank_movements"]
HEAD = ",".join(c.name for c in COLUMNS)


@pytest.mark.parametrize(("text", "number_format", "answer"), [
    ("1,234.56", "1,234.56", "1234.56"), ("1234.5", "1,234.56", "1234.5"), ("1,234,567", "1,234.56", "1234567"),
    ("1.234,56", "1.234,56", "1234.56"), ("1.234", "1.234,56", "1234"), ("1234,5", "1.234,56", "1234.5"),
    ("12,34,567.89", "12,34,567.89", "1234567.89"), ("1,00,000", "12,34,567.89", "100000"),
    ("1.234", "1,234.56", None), ("1,234", "1.234,56", None), ("12,34,567.89", "1,234.56", None),
    ("1,234,567", "12,34,567.89", None), ("1.234,56", "1,234.56", None), ("12,34", "1,234.56", None),
    ("-5", "1,234.56", None), ("$5", "1,234.56", None), ("1e5", "1,234.56", None), ("", "1,234.56", None),
    ("٣", "1,234.56", None), ("9" * 16, "1,234.56", None),
    (1234.56, "1.234,56", "1234.56"), (0.1, "1,234.56", "0.1"), (1.234, "1,234.56", None), (True, "1,234.56", None),
    (-5, "1,234.56", None), (float("inf"), "1,234.56", None),
])
def test_a_number_is_read_only_in_the_chosen_format(text, number_format, answer):
    assert read_amount(text, number_format) == (None if answer is None else Decimal(answer))


@pytest.mark.parametrize(("name", "data", "words"), [
    ("a.csv", b"", "empty"), ("a.pdf", b"x", ".csv and .xlsx"), ("a.xlsx", b"not a zip", "cannot open"),
    ("a.csv", b"\xff\xfe\x00a", "cannot read the letters"), ("a.csv", HEAD.encode(), "no rows"),
    ("a.csv", b"reference\nX", "missing: bank_reference"), ("a.csv", f"{HEAD},colour\n1".encode(), "colour"),
    ("a.csv", f"{HEAD},amount\n1".encode(), "twice: amount"), ("a.csv", f'{HEAD}\n"open'.encode(), "not closed"),
    ("a.csv", (HEAD + "\n" + "x\n" * 5001).encode(), "more than 5,000 rows"),
])
def test_a_file_that_cannot_be_read_says_why(name, data, words):
    with pytest.raises(BadFile, match=words.replace(".", r"\.")):
        read_file.read_rows(name, data, COLUMNS)


def test_large_files_are_refused(monkeypatch):
    with pytest.raises(BadFile, match="5 MB"):
        read_file.read_rows("a.csv", b"x" * (read_file.MOST_BYTES + 1), COLUMNS)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("big", b"0" * 2000)
    monkeypatch.setattr(read_file, "MOST_UNPACKED", 1000)
    with pytest.raises(BadFile, match="too large when it is opened"):
        read_file.read_rows("a.xlsx", packed.getvalue(), COLUMNS)


def test_empty_rows_are_skipped_but_row_numbers_stay():
    rows = read_file.read_rows("a.CSV", f"\ufeff{HEAD.replace(',', ';')}\n\nB1;R1\n".encode(), COLUMNS)
    assert [r.number for r in rows] == [3] and rows[0].values["bank_reference"] == "B1"


def test_excel_formulas_stay_text():
    book = Workbook()
    book.active.append([c.name for c in COLUMNS])
    book.active.append(["=1+1"])
    file = io.BytesIO()
    book.save(file)
    assert read_file.read_rows("a.xlsx", file.getvalue(), COLUMNS)[0].values["bank_reference"] == "=1+1"
