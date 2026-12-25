"""
File:    app/api/v1/facts/services/entry_check.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The one check for every bank entry, whatever file it came from. It answers: does this entry count today,
         or is it held, and why? Only entries that count reach matching, balances and cases.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.api.v1.facts.services.open_days import next_open
from app.core.clock import zone
from app.models import Account

COUNTS_TODAY = "COUNTS_TODAY"
HELD_PRIOR_DAY = "HELD_PRIOR_DAY"
HELD_FUTURE = "HELD_FUTURE"
HELD_VALUE_DATE = "HELD_VALUE_DATE"
HELD_UNCLEAR = "HELD_UNCLEAR"
HELD_PENDING = "HELD_PENDING"
HELD_INFO = "HELD_INFO"
HELD_CONFLICT = "HELD_CONFLICT"
HELD_POSSIBLE_COPY = "HELD_POSSIBLE_COPY"
HELD_REVERSAL = "HELD_REVERSAL"
HELD_UNKNOWN_BANK = "HELD_UNKNOWN_BANK"

WHY = {
    HELD_PRIOR_DAY: "The booking date is before today, so this may already be in the opening balance",
    HELD_FUTURE: "The booking date or time is in the future",
    HELD_VALUE_DATE: "The money can only be used from its value date, which is later than today",
    HELD_UNCLEAR: "The booking date or the status is not known",
    HELD_PENDING: "The bank has not booked it yet",
    HELD_INFO: "The bank sent it for information only, so it never counts",
    HELD_CONFLICT: "It does not agree with an entry that already counts",
    HELD_POSSIBLE_COPY: "It may be a copy of an entry that came in another message",
    HELD_REVERSAL: "The bank gives money back, but CLEM cannot find the first entry",
    HELD_UNKNOWN_BANK: "CLEM does not know this bank",
}
NO_VALUE_DATE = "value date not given"


@dataclass(frozen=True)
class EntryDates:
    """The dates of one entry, as the bank wrote them. A date without a time stays without a time."""

    booked_at: datetime | None = None  # only when the bank gave a time
    booked_on: date | None = None  # only when the bank gave a date without a time
    value_at: datetime | None = None
    value_on: date | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class DateResult:
    state: str
    booking_date: date | None
    value_date: date | None
    notes: list[str]

    @property
    def held(self) -> bool:
        return self.state != COUNTS_TODAY


def business_date(account: Account | None, moment: datetime) -> date:
    """The business day of a moment on this account, from its calendar. Without one it is CLEM's own day."""
    calendar = account.calendar if account else None
    if calendar is None:
        return moment.astimezone(zone()).date()
    local = moment.astimezone(ZoneInfo(calendar.time_zone) if calendar.time_zone else zone())
    day = local.date()
    closes = calendar.closes_on(day)
    if closes and local.strftime("%H:%M") >= closes:
        day += timedelta(days=1)  # the bank is closed, so this belongs to the next day
    return next_open(calendar, day)


def is_reached(booked_at: datetime | None, booking_date: date, account: Account | None, now: datetime) -> bool:
    """Has the clock reached the booking? Without a time, only the dates are compared."""
    return booked_at <= now if booked_at else booking_date <= business_date(account, now)


def check_entry(account: Account | None, dates: EntryDates, now: datetime, status: str | None = None) -> DateResult:
    """First the status of the bank, then the dates. A format without a status sends only booked entries."""
    today = business_date(account, now)
    booked = business_date(account, dates.booked_at) if dates.booked_at else dates.booked_on
    value = business_date(account, dates.value_at) if dates.value_at else dates.value_on
    notes = list(dates.notes)
    if status == "PDNG":
        state = HELD_PENDING
    elif status == "INFO":
        state = HELD_INFO
    elif status not in (None, "BOOK"):
        state = HELD_UNCLEAR
        notes.append(f"unknown status {status}")
    elif booked is None:
        state = HELD_UNCLEAR
    elif not is_reached(dates.booked_at, booked, account, now):
        state = HELD_FUTURE
    elif booked < today:
        state = HELD_PRIOR_DAY
    elif value and value > today:
        state = HELD_VALUE_DATE
    else:
        state = COUNTS_TODAY
    return DateResult(state, booked, value, [*notes, *([] if value else [NO_VALUE_DATE])])
