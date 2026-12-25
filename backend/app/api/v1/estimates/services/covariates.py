"""
File:    app/api/v1/estimates/services/covariates.py
Feature: Predict cash (3)
Purpose: What the forecast may know about a day besides past cash: the weekday, the ends of the month, holidays around
         it, closed partner countries and paydays. Everything here is known before the day begins.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from app.api.v1.facts.services.open_days import first_open_of_month, last_open_of_month, month_end
from app.models import Calendar, CalendarHoliday

ONE = timedelta(days=1)
WEEKDAY = "weekday"
SPECIAL = {"first_open_day": "first open day of the month", "last_open_day": "last open day of the month",
           "before_holiday": "day before a holiday", "after_holiday": "day after a holiday",
           "partner_closed": "a partner country is closed", "payday": "payday"}
NAMES = (WEEKDAY, *SPECIAL)
Marks = dict[str, str | float]


@dataclass(frozen=True)
class Knowledge:
    """The calendars and paydays, with the day on which CLEM learned each of them."""

    calendars: tuple[Calendar, ...] = ()
    pay_days: tuple[tuple[date, tuple[int, ...]], ...] = ()  # known on, days of the month. The newest is the last

    def marks(self, calendar: Calendar | None, day: date, today: date) -> Marks:
        """What was known about `day` when `today` began. What was loaded later is not used."""
        mine = calendar and _known(calendar, today)
        found: Marks = {
            WEEKDAY: str(day.weekday()),
            "first_open_day": day == first_open_of_month(mine, day),
            "last_open_day": day == last_open_of_month(mine, day),
            "before_holiday": _next_is_holiday(mine, day, ONE), "after_holiday": _next_is_holiday(mine, day, -ONE),
            "partner_closed": any(_known(c, today).closed_on(day) for c in self.calendars
                                  if calendar is None or c.code != calendar.code),
            "payday": self._payday(day, today)}
        return {k: v if k == WEEKDAY else float(v) for k, v in found.items()}

    def _payday(self, day: date, today: date) -> bool:
        lists = [days for known_on, days in self.pay_days if known_on <= today]
        return bool(lists) and day.day in {min(d, month_end(day).day) for d in lists[-1]}


def _known(calendar: Calendar, today: date) -> Calendar:
    """A holiday that was loaded late still teaches something, from the day on which it was loaded."""
    return Calendar(code=calendar.code, open_days=calendar.open_days, holidays=[
        CalendarHoliday(day=h.day, name=h.name, closes_early=h.closes_early, counts=True)
        for h in calendar.holidays if h.known_on <= today])


def _next_is_holiday(calendar: Calendar | None, day: date, step: timedelta) -> bool:
    """The next usual open day in this direction. A weekend in between changes nothing."""
    if calendar is None or not calendar.open_days:
        return False
    day += step
    while day.weekday() not in calendar.open_days:
        day += step
    return calendar.closed_on(day)


def is_special(marks: Marks) -> bool:
    return any(marks[name] for name in SPECIAL)


def used(rows: Iterable[Marks]) -> list[str]:
    """The names that say something in these days. One that is always the same teaches nothing."""
    rows = list(rows)
    return [name for name in NAMES if len({row[name] for row in rows}) > 1]
