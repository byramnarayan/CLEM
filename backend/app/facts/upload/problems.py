"""One mistake in a file: where it is, and how to fix it."""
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
