"""
File:    app/api/v1/facts/services/readers/upload/samples.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Sample files that always work: they use today's demo date, and times that fit the demo
         clock.
Moved:   from app/facts/upload/samples.py. Only the imports changed.
"""
import csv
import io
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

from openpyxl import Workbook

from app.api.v1.facts.services.readers.upload.columns import KINDS, USES
from app.core.clock import zone

NEW_BANK, NEW_ACCOUNT = "Lakeside Bank", "EUR-STYLE-USD-9"
DELAYS = (4, 9, 2, 15, 7, 21, 33, 5, 12, 48, 3, 18, 66, 8, 11, 95, 6, 14, 27, 1, 130, 10, 39, 16, 5, 74, 9, 22, 13, 180)


def _past_delays(today: date) -> list[dict]:
    rows = []
    for number, delay in enumerate(DELAYS):
        day = today - timedelta(days=len(DELAYS) - number)
        came = datetime.combine(day, time(13)) + timedelta(minutes=delay)
        rows.append({"bank": NEW_BANK, "expected_time": f"{day} 13:00", "actual_time": f"{came:%Y-%m-%d %H:%M}",
                     "amount": 500000 + 25000 * number})
    return rows


def _past_unplanned(today: date) -> list[dict]:
    """Ten past days: a little money comes in every morning and leaves every afternoon."""
    return [{"account": NEW_ACCOUNT, "date": today - timedelta(days=back),
             "half_hour": f"{8 + n // 2:02d}:{n % 2 * 30:02d}",
             "net_amount": (1 if n < 10 else -1) * (6000 + 700 * ((n * 3 + back) % 7))}
            for back in range(10, 0, -1) for n in range(20)]


# The files with your own bank. They show the first steps: banks, then aliases, then accounts, then history.
OWN: dict[str, Callable[[date], list[dict]]] = {
    "banks": lambda today: [{"name": NEW_BANK, "group": "regional banks", "bic": "LKSDUS33", "agent": "Atlas Clearing",
                             "tolerance_minutes": 15}],
    "aliases": lambda today: [{"alias": "LAKESIDE BK", "bank": NEW_BANK},
                              {"alias": "KESTREL BK", "bank": "Kestrel Bank"}],
    "accounts": lambda today: [{
        "code": NEW_ACCOUNT, "name": "USD Lakeside", "bank": NEW_BANK, "currency": "USD", "opening_balance": 1000000,
        "opening_balance_date": today, "minimum_balance": 100000, "permitted_use": USES[1], "calendar": "IN"}],
    "past_delays": _past_delays, "past_unplanned": _past_unplanned}


def sample(kind: str, ending: str, now: datetime) -> bytes:
    names = [c.name for c in KINDS[kind]]
    lines = [names, *([row.get(name, "") for name in names] for row in _rows(kind, now))]
    if ending == "csv":
        return as_csv(kind, _rows(kind, now))
    book = Workbook()
    sheet = book.active
    sheet.title = "Data"
    for line in lines:
        sheet.append(line)
    notes = book.create_sheet("What each column means")
    for column in KINDS[kind]:
        notes.append([column.name, column.help, "needed" if column.required else "can be empty"])
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def as_csv(kind: str, rows: list[dict]) -> bytes:
    names, text = [c.name for c in KINDS[kind]], io.StringIO()
    csv.writer(text, lineterminator="\r\n").writerows([names, *([row.get(n, "") for n in names] for row in rows)])
    return text.getvalue().encode("utf-8-sig")


def _rows(kind: str, now: datetime) -> list[dict]:
    here = now.astimezone(zone())
    if kind in OWN:
        return OWN[kind](here.date())
    base = {"account": "NOSTRO-USD-1", "currency": "USD", "date": here.date().isoformat()}

    def later(hours: float) -> str:
        """Stays on the same day."""
        moment = here + timedelta(hours=hours)
        return moment.strftime("%H:%M") if moment.date() == here.date() else "23:59"

    def earlier(minutes: int) -> str:
        moment = here - timedelta(minutes=minutes)
        return moment.strftime("%H:%M") if moment.date() == here.date() else "00:00"

    receipt = base | {"reference": "UPL-1001", "counterparty": "Juniper Bank", "direction": "in", "amount": 250000}
    if kind == "bank_movements":
        return [receipt | {"bank_reference": "BNK-5001", "time": earlier(5)},
                base | {"bank_reference": "BNK-5002", "reference": "UPL-2001", "counterparty": "Aldgate Bank",
                        "direction": "in", "amount": 90000, "time": earlier(2)}]
    return [receipt | {"kind": "Loan repayment", "time": later(1)},
            base | {"reference": "UPL-1002", "counterparty": "Oakhurst Bank", "direction": "out",
                    "kind": "Vendor batch", "amount": 120000, "time": later(3), "fixed_deadline": "no",
                    "late_charge": 300}]
