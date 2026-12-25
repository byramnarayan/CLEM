"""
File:    app/api/v1/facts/services/open_days.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Is a calendar open on a day? One place for weekends and holidays, for the business day and for payouts.
"""
from datetime import date, timedelta

from app.models import Calendar

ONE = timedelta(days=1)
LONGEST_CLOSED = 30  # days. A calendar that is closed longer than this has a mistake in it


def is_open(calendar: Calendar | None, day: date) -> bool:
    """Without a calendar every day is open."""
    return calendar is None or day.weekday() in calendar.open_days and not calendar.closed_on(day)


def next_open(calendar: Calendar | None, day: date) -> date:
    """This day, or the first open one after it."""
    return _look(calendar, day, ONE)


def last_open(calendar: Calendar | None, day: date) -> date:
    """This day, or the last open one before it."""
    return _look(calendar, day, -ONE)


def _look(calendar: Calendar | None, day: date, step: timedelta) -> date:
    for _ in range(LONGEST_CLOSED):
        if is_open(calendar, day):
            return day
        day += step
    return day


def month_end(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1) - ONE


def first_open_of_month(calendar: Calendar | None, day: date) -> date:
    return next_open(calendar, day.replace(day=1))


def last_open_of_month(calendar: Calendar | None, day: date) -> date:
    return last_open(calendar, month_end(day))


def years_missing(calendar: Calendar | None, today: date) -> list[int]:
    """The years without holidays that people must know about: this one, and from December the next one. A calendar
    that is open every day needs none."""
    if calendar is None or len(calendar.open_days) == 7:
        return []
    known = {h.day.year for h in calendar.holidays}
    return [y for y in (today.year, *([today.year + 1] if today.month == 12 else [])) if y not in known]
