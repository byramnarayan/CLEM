"""Phase 8, part C: open days and repeating payouts, without a database."""
from datetime import date

import pytest

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.open_days import last_open_of_month, years_missing
from app.api.v1.facts.services.repeating import planned_on
from app.core.clock import at_local
from app.models import Account, Calendar, CalendarHoliday, RepeatingPayment


def us(*days: str, early: dict | None = None, counts: bool = True) -> Account:
    holidays = [CalendarHoliday(day=date.fromisoformat(d), name="Closed", counts=counts,
                                closes_early=(early or {}).get(d))
                for d in (*days, *(early or {}))]
    return Account(calendar=Calendar(code="US", time_zone="America/New_York", closes="19:00", open_days=[0, 1, 2, 3, 4],
                                     holidays=holidays))


def paid(account: Account, first: str, last: str, **rule) -> list[str]:
    row = RepeatingPayment(id=1, **{"starts": date(2027, 1, 1), "ends": None, "on_day": None, "if_closed": "day before",
                                    **rule})
    days = (date.fromordinal(n) for n in range(date.fromisoformat(first).toordinal(),
                                               date.fromisoformat(last).toordinal() + 1))
    open_days = [d for d in days if d.weekday() < 5 and not account.calendar.closed_on(d)]
    return [f"{d:%m-%d}" for d in open_days for _ in planned_on(row, account, d)]


# 125
def test_the_business_day_jumps_over_a_holiday_like_over_a_weekend():
    friday_there = at_local(date(2027, 3, 5), "12:00")  # 01:30 in New York
    assert business_date(us(), friday_there) == date(2027, 3, 5)
    assert business_date(us("2027-03-05"), friday_there) == date(2027, 3, 8)
    assert business_date(us("2027-03-05", "2027-03-08"), friday_there) == date(2027, 3, 9)
    assert business_date(us("2027-03-05", counts=False), friday_there) == date(2027, 3, 5)  # it was loaded too late
    evening = at_local(date(2027, 3, 5), "03:00")  # Thursday 16:30 in New York
    assert business_date(us(early={"2027-03-04": "13:00"}), evening) == date(2027, 3, 5)
    assert business_date(us(), evening) == date(2027, 3, 4)


# 127
def test_a_missing_calendar_year_is_known_and_next_year_only_from_december():
    calendar = us("2027-07-05").calendar
    assert years_missing(us().calendar, date(2027, 3, 1)) == [2027]
    assert years_missing(calendar, date(2027, 11, 30)) == [] and years_missing(calendar, date(2027, 12, 1)) == [2028]
    assert years_missing(None, date(2027, 3, 1)) == []


# 128
@pytest.mark.parametrize(("rule", "expected"), [
    ({"repeats": "weekly", "on_day": 4}, ["02-05", "02-12", "02-19", "02-26"]),
    ({"repeats": "monthly", "on_day": 31}, ["02-26"]),  # the 28th is a Sunday
    ({"repeats": "monthly", "on_day": 31, "if_closed": "day after"}, ["02-01"]),  # January 31 is a Sunday
    ({"repeats": "monthly", "on_day": 31, "if_closed": "skip"}, []),
    ({"repeats": "last business day"}, ["02-26"]),
    ({"repeats": "weekly", "on_day": 0, "starts": date(2027, 2, 9), "ends": date(2027, 2, 21)}, ["02-12"]),
])
def test_a_payout_falls_on_the_right_open_day(rule, expected):
    account = us("2027-02-15") if rule.get("on_day") == 0 else us()
    assert paid(account, "2027-02-01", "2027-02-28", **rule) == expected


def test_the_last_business_day_jumps_over_a_holiday():
    assert last_open_of_month(us("2027-02-26").calendar, date(2027, 2, 3)) == date(2027, 2, 25)
    assert paid(us("2027-02-26"), "2027-02-01", "2027-02-28", repeats="last business day") == ["02-25"]
