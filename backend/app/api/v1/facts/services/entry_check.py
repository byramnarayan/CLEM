"""
File:    app/api/v1/facts/services/entry_check.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The one date check for every bank entry, whatever file it came from. It answers: does this entry count today,
         or is it held, and why? Only entries that count reach matching, balances and cases.
"""
from dataclasses import dataclass
from datetime import date, datetime

from app.core.clock import zone
from app.models import Account

COUNTS_TODAY = "COUNTS_TODAY"
HELD_PRIOR_DAY = "HELD_PRIOR_DAY"
HELD_FUTURE = "HELD_FUTURE"
HELD_VALUE_DATE = "HELD_VALUE_DATE"
HELD_UNCLEAR = "HELD_UNCLEAR"

WHY = {
    HELD_PRIOR_DAY: "The booking date is before today, so this may already be in the opening balance",
    HELD_FUTURE: "The booking date or time is in the future",
    HELD_VALUE_DATE: "The money can only be used from its value date, which is later than today",
    HELD_UNCLEAR: "The booking date is not known",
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
    """The business day of a moment on this account. Every account uses CLEM's time zone until Phase 6."""
    return moment.astimezone(zone()).date()


def is_reached(booked_at: datetime | None, booking_date: date, account: Account | None, now: datetime) -> bool:
    """Has the clock reached the booking? Without a time, only the dates are compared."""
    return booked_at <= now if booked_at else booking_date <= business_date(account, now)


def check_entry(account: Account | None, dates: EntryDates, now: datetime) -> DateResult:
    today = business_date(account, now)
    booked = business_date(account, dates.booked_at) if dates.booked_at else dates.booked_on
    value = business_date(account, dates.value_at) if dates.value_at else dates.value_on
    if booked is None:
        state = HELD_UNCLEAR
    elif not is_reached(dates.booked_at, booked, account, now):
        state = HELD_FUTURE
    elif booked < today:
        state = HELD_PRIOR_DAY
    elif value and value > today:
        state = HELD_VALUE_DATE
    else:
        state = COUNTS_TODAY
    return DateResult(state, booked, value, [*dates.notes, *([] if value else [NO_VALUE_DATE])])
