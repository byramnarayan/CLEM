"""
File:    app/api/v1/facts/services/repeating.py
Feature: Read bank data and match feeds (1, 2)
Purpose: A payout that is known is a plan, and not a forecast. At each new day CLEM adds the payments of that day to the
         plan. Running it twice adds nothing twice.
"""
from calendar import monthrange
from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.open_days import last_open, last_open_of_month, next_open
from app.core.clock import at_local
from app.models import Account, ExpectedFlow, RepeatingPayment

WEEKLY, MONTHLY, LAST_OPEN = "weekly", "monthly", "last business day"
BEFORE, AFTER, SKIP = "day before", "day after", "skip"
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MARK = "REP-"  # the start of every reference
AROUND = 12  # days. A payout that falls on a closed day moves by no more than this


def planned_on(payout: RepeatingPayment, account: Account, day: date, past: bool = False) -> list[date]:
    """The dates of the payout that are paid on this open day. Usually none, or the day itself. `past` also looks
    at the time before CLEM knew the payout."""
    found = []
    for gap in range(-AROUND, AROUND + 1):
        wanted = day + timedelta(days=gap)
        if _falls_on(payout, account, wanted, past) and _paid_on(payout, account, wanted) == day:
            found.append(wanted)
    return found


def _falls_on(payout: RepeatingPayment, account: Account, day: date, past: bool) -> bool:
    if day < payout.starts and not past or payout.ends and day > payout.ends:
        return False
    if payout.repeats == WEEKLY:
        return day.weekday() == payout.on_day
    if payout.repeats == MONTHLY:  # day 31 in a shorter month is its last day
        return day.day == min(payout.on_day, monthrange(day.year, day.month)[1])
    return day == last_open_of_month(account.calendar, day)


def _paid_on(payout: RepeatingPayment, account: Account, wanted: date) -> date | None:
    open_day = (last_open if payout.if_closed == BEFORE else next_open)(account.calendar, wanted)
    return open_day if open_day == wanted or payout.if_closed != SKIP else None


def reference_of(payout: RepeatingPayment, wanted: date) -> str:
    return f"{MARK}{payout.id}-{wanted:%Y%m%d}"


def _moment(account: Account, day: date, clock: str) -> datetime:
    """The time is our local time. For an account far away, it can be on the date before or after its business day."""
    near = [at_local(day + timedelta(days=n), clock) for n in (0, 1, -1)]
    return next((m for m in near if business_date(account, m) == day), near[0])


def payments_for(session: Session, account: Account, day: date, new_id: Callable[[], int]) -> list[ExpectedFlow]:
    """The payments of this account on this day that are not in the plan yet."""
    wanted = {reference_of(p, on): p for p in session.scalars(select(RepeatingPayment).where(
        RepeatingPayment.account_id == account.id).order_by(RepeatingPayment.id)) for on in planned_on(p, account, day)}
    if not wanted:
        return []
    known = set(session.scalars(select(ExpectedFlow.reference).where(ExpectedFlow.reference.in_(wanted))))
    return [ExpectedFlow(
        id=new_id(), reference=reference, account_id=account.id, counterparty_id=p.counterparty_id,
        direction=p.direction, kind=p.name[:40], amount=p.amount, due_at=_moment(account, day, p.at_time),
        hard_deadline=p.hard_deadline, late_charge=p.late_charge, settled_amount=Decimal(0), charge_amount=Decimal(0),
        status="open") for reference, p in wanted.items() if reference not in known]
