"""
File:    app/api/v1/facts/services/readers/upload/fields.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Checks one row. Each problem says what is wrong and how to fix it.
Moved:   from app/facts/upload/fields.py. Only the imports changed.
"""
from datetime import date, datetime, time
from decimal import Decimal

from app.api.v1.facts.services.readers.upload.numbers import read_amount
from app.api.v1.facts.services.readers.upload.problems import RowProblem
from app.api.v1.facts.services.readers.upload.read_file import Row
from app.core.clock import at_local, show_time, zone
from app.reference_cache import Reference


class RowReader:
    """Reads the values of one row and collects every problem, so a person can fix them all at once."""

    def __init__(self, row: Row, reference: Reference, now: datetime, number_format: str) -> None:
        self.row, self.reference, self.now, self.number_format = row, reference, now, number_format
        self.problems: list[RowProblem] = []
        if any(str(v or "").strip() for v in row.values.get("", [])):
            self.wrong("(extra)", "This row has more values than there are columns. Put quotation marks around a "
                                  "value that has a comma in it.")

    def raw(self, column: str) -> object:
        value = self.row.values.get(column)
        return value.strip() if isinstance(value, str) else value

    def wrong(self, column: str, fix: str) -> None:
        value = self.raw(column)
        self.problems.append(RowProblem(self.row.number, column, "" if value is None else str(value), fix))

    def text(self, column: str, longest: int, required: bool = True) -> str:
        value = self.raw(column)
        text = "" if value is None else str(value)
        if not text and required:
            self.wrong(column, "This is empty. Fill it in.")
        elif text.startswith("="):
            self.wrong(column, "Formulas are not allowed. Paste the value instead.")
        elif len(text) > longest:
            self.wrong(column, f"This is too long. Use {longest} characters or fewer.")
        elif not text.isprintable():
            self.wrong(column, "This has a line break or a hidden character. Type it again.")
        return text

    def one_of(self, column: str, choices: tuple[str, ...], if_empty: str | None = None) -> str:
        text = str(self.raw(column) or "").lower()
        if not text and if_empty is not None:
            return if_empty
        if text not in choices:
            self.wrong(column, f"Write {' or '.join(choices)}.")
        return text

    def account(self):
        account = self.reference.account_by_code.get(str(self.raw("account") or ""))
        if account is None:
            self.wrong("account", f"CLEM does not know this account. Use one of: "
                                  f"{', '.join(sorted(self.reference.account_by_code))}.")
        return account

    def currency(self, account) -> str:
        text = str(self.raw("currency") or "").upper()
        if account is not None and text != account.currency:
            self.wrong("currency", f"{account.name} is in {account.currency}. Write {account.currency}.")
        return text

    def party(self, required: bool) -> str:
        name = str(self.raw("counterparty") or "")
        if (name or required) and name not in self.reference.party_by_name:
            self.wrong("counterparty", f"CLEM does not know this bank. Use one of: "
                                       f"{', '.join(sorted(self.reference.party_by_name))}.")
        return name

    def amount(self, column: str = "amount", required: bool = True) -> Decimal | None:
        value = self.raw(column)
        if value in (None, "") and not required:
            return None
        found = None if value in (None, "") else read_amount(value, self.number_format)
        if found is None:
            self.wrong(column, f"This is not a number like {self.number_format}. Use two decimals at most, and no "
                               "currency sign or minus.")
        elif found == 0:
            self.wrong(column, "The amount must be more than zero.")
        return found

    def moment(self) -> datetime | None:
        """The date and time together. Only the demo day is accepted."""
        found = self.any_moment()
        if found is None:
            return None
        day = found.astimezone(zone()).date()
        today = self.now.astimezone(zone()).date()
        if day != today:
            self.wrong("date", f"CLEM works on one day at a time. Today is {today.isoformat()}.")
            return None
        return found

    def any_moment(self) -> datetime | None:
        """The date and time together. The shared date check decides about the day."""
        day, clock = self._day(), self._clock()
        return None if day is None or clock is None else at_local(day, clock)

    def _day(self) -> date | None:
        value = self.raw("date")
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return datetime.strptime(str(value or ""), "%Y-%m-%d").date()
        except ValueError:
            self.wrong("date", "Write the year first, for example "
                               f"{self.now.astimezone(zone()).date().isoformat()}.")
            return None

    def _clock(self) -> str | None:
        value = self.raw("time")
        if isinstance(value, time | datetime):
            return value.strftime("%H:%M")
        try:
            return datetime.strptime(str(value or ""), "%H:%M").strftime("%H:%M")
        except ValueError:
            self.wrong("time", f"Write the time with 24 hours, for example {show_time(self.now)}.")
            return None
