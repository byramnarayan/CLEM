"""
File:    app/api/v1/facts/services/readers/mt940.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Reads older SWIFT statements: MT940 and MT950.
Moved:   from app/facts/adapters/mt940.py. Only the imports changed.
"""
import re
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

from app.api.v1.facts.services.entry_check import EntryDates
from app.api.v1.facts.services.readers.base import (
    BadMessage,
    EntryRefs,
    NormalEvent,
    StatementPage,
    quiet_day,
    real_reference,
)

# :61: value date, optional entry date (month and day), credit or debit, amount, type, reference
LINE_61 = re.compile(
    r"^(?P<date>\d{6})(?P<entry>\d{4})?(?P<side>RC|RD|C|D)[A-Z]?(?P<amount>\d+,\d{0,2})"
    r"[A-Z][A-Z0-9]{3}(?P<reference>[^/\n]{1,16})(?://(?P<servicer>[^\n]{1,16}))?"
)
BALANCE = re.compile(r"^([CD])(\d{6})[A-Z]{3}(\d+,\d{0,2})")


def _fields(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^:(\d{2}[A-Z]?):", text.replace("\r", ""))
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def _day(text: str) -> date:
    try:
        return datetime.strptime(text, "%y%m%d").date()
    except ValueError as error:
        raise BadMessage(f"Bad date: {text}") from error


def _entry_day(entry: str, value: date) -> date | None:
    """The entry date has no year, so take the year that puts it closest to the value date."""
    days = []
    for year in (value.year - 1, value.year, value.year + 1):
        try:
            days.append(date(year, int(entry[:2]), int(entry[2:])))
        except ValueError:
            continue  # 29 February exists only in some years
    return min(days, key=lambda d: abs(d - value), default=None)


def _dates(found: re.Match, closing: str) -> EntryDates:
    """An entry has dates and no time. Without an entry date, the date of the closing balance is used."""
    value, notes = _day(found["date"]), ["time not given"]
    booked = _entry_day(found["entry"], value) if found["entry"] else None
    if not found["entry"] and re.match(r"[CD]\d{6}", closing):
        booked = _day(closing[1:7])
        notes.append("booking date taken from the closing balance date")
    return EntryDates(booked_on=booked, value_on=value, notes=tuple(notes))


def _balance(text: str) -> tuple[Decimal, date] | None:
    found = BALANCE.match(text)
    if not found:
        return None
    return Decimal(found[3].replace(",", ".")) * (1 if found[1] == "C" else -1), _day(found[2])


def _page(fields: dict, events: list[NormalEvent]) -> StatementPage | None:
    """60F and 62F are balances of the statement. 60M and 62M are balances between two pages."""
    opening = _balance(fields.get("60F") or fields.get("60M") or "")
    closing = _balance(fields.get("62F") or fields.get("62M") or "")
    if not closing:
        return None  # without a closing balance there is nothing to check
    number, _, page = fields.get("28C", fields["20"]).partition("/")
    return StatementPage(
        number=number[:80], page=int(page) if page.isdecimal() else 1, last_page="62F" in fields, intraday=False,
        opens_day="60F" in fields, opening=opening and opening[0], closing=closing[0], business_date=closing[1],
        total=sum((Decimal(e.payload["amount"]) * (1 if e.payload["direction"] == "in" else -1) for e in events),
                  Decimal(0)))


def parse_mt(text: str, source: str) -> list[NormalEvent]:
    fields = _fields(text)
    single = dict(fields)
    statement, account = single.get("20"), single.get("25")
    opening = single.get("60F") or single.get("60M") or ""
    closing = single.get("62F") or single.get("62M") or ""
    currency = opening[7:10]
    if not statement or not account or not re.fullmatch(r"[A-Z]{3}", currency):
        raise BadMessage("The statement number, account or currency is missing.")
    page = single.get("28C", "1").replace("/", "-")

    events: list[NormalEvent] = []
    for tag, value in fields:
        if tag == "61":
            found = LINE_61.match(value)
            if not found:
                raise BadMessage(f"This line cannot be read: {value[:40]}")
            position = len(events) + 1
            # RC cancels a credit, so cash goes out. RD cancels a debit, so cash comes in.
            direction = "in" if found["side"] in ("C", "RD") else "out"
            amount = Decimal(found["amount"].replace(",", "."))
            if amount <= 0:
                raise BadMessage("The amount must be more than zero.")
            dates = _dates(found, closing)
            events.append(
                NormalEvent(
                    source=source,
                    message_id=f"{statement}/{page}/{position}",
                    type="cash_movement",
                    happened_at=None,
                    payload={
                        "account": account,
                        "currency": currency,
                        "direction": direction,
                        "amount": str(amount),
                        "reference": found["reference"].strip(),
                        "counterparty": None,
                        "unscheduled": False,
                        "booking_date": dates.booked_on and dates.booked_on.isoformat(),
                        "bank_dates": [str(dates.booked_on), found["date"]],
                    },
                    raw=text,
                    dates=dates,
                    refs=EntryRefs(servicer_ref=real_reference(found["servicer"]),
                                   end_to_end_id=real_reference(found["reference"]),
                                   reversal=found["side"] in ("RC", "RD")),
                )
            )
    page_of_all = _page(single, events)
    if not events and page_of_all:
        return [quiet_day(source, f"{statement}/{page}", account, page_of_all)]
    if not events:
        raise BadMessage("No cash entries were found.")
    return [replace(event, statement=page_of_all) for event in events]
