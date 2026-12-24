"""
File:    app/api/v1/report/services/workbook.py
Feature: Checks and report (11)
Purpose: A small helper that writes plain, readable Excel sheets.
Moved:   from app/report/workbook.py. Only the imports changed.
"""
from collections.abc import Iterable
from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEAD = PatternFill("solid", fgColor="12304F")
WRAP = Alignment(wrap_text=True, vertical="top")
MONEY = "#,##0.00"


class Report:
    def __init__(self) -> None:
        self.book = Workbook(write_only=True)

    def sheet(self, name: str, widths: list[int], blocks: Iterable[tuple[str, list[str], list[list]]]) -> None:
        """Each block is a title, column names and rows."""
        page = self.book.create_sheet(name)
        page.sheet_view.showGridLines = False
        for number, width in enumerate(widths):
            page.column_dimensions["ABCDEFGHIJ"[number]].width = width
        for title, columns, rows in blocks:
            page.append([_cell(page, title, Font(bold=True, size=13))])
            if columns:
                page.append([_cell(page, c, Font(bold=True, color="FFFFFF"), HEAD) for c in columns])
            for row in rows or [["Nothing to show"]]:
                page.append([_cell(page, value) for value in row])
            page.append([])

    def as_bytes(self) -> bytes:
        file = BytesIO()
        self.book.save(file)
        return file.getvalue()


def _cell(page, value, font: Font | None = None, fill: PatternFill | None = None) -> WriteOnlyCell:
    if isinstance(value, datetime):
        raise TypeError("Turn times into words first, so everybody reads the same time zone.")
    cell = WriteOnlyCell(page, value)
    if isinstance(value, str):
        cell.data_type = "s"  # text from another bank that starts with "=" must stay text, never a formula
    elif isinstance(value, float):
        cell.number_format = MONEY
    cell.alignment = WRAP
    if font:
        cell.font = font
    if fill:
        cell.fill = fill
    return cell
