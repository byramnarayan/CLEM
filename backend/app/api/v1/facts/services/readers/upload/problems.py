"""
File:    app/api/v1/facts/services/readers/upload/problems.py
Feature: Read bank data and match feeds (1, 2)
Purpose: One mistake in a file: where it is, and how to fix it.
Moved:   from app/facts/upload/problems.py. Only the imports changed.
"""
from dataclasses import asdict, dataclass

from app.core.errors import ClemError


@dataclass(frozen=True)
class RowProblem:
    row: int  # the row number that Excel shows. Row 1 has the column names
    column: str
    value: str
    fix: str

    def shown(self) -> dict:
        return {**asdict(self), "value": self.value[:60]}


class BadFile(ClemError):
    """The whole file cannot be read, so there are no rows to check."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "bad_file")
