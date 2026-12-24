"""
File:    app/api/v1/facts/services/readers/upload/samples.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Sample files that always work: they use today's demo date, and times that fit the demo
         clock.
Moved:   from app/facts/upload/samples.py. Only the imports changed.
"""
import csv
import io
from datetime import datetime, timedelta

from openpyxl import Workbook

from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.core.clock import zone


def sample(kind: str, ending: str, now: datetime) -> bytes:
    names = [c.name for c in KINDS[kind]]
    lines = [names, *([row.get(name, "") for name in names] for row in _rows(kind, now))]
    if ending == "csv":
        text = io.StringIO()
        csv.writer(text, lineterminator="\r\n").writerows(lines)
        return text.getvalue().encode("utf-8-sig")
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


def _rows(kind: str, now: datetime) -> list[dict]:
    here = now.astimezone(zone())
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
