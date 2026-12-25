"""
File:    app/api/v1/facts/services/past_flows.py
Feature: Read bank data and match feeds (1, 2)
Purpose: In a live system the unplanned cash of a finished day becomes real history for the forecast. A day with a hole
         in it is left out, because a forecast that learns from it would be wrong.
"""
from datetime import date

from sqlalchemy import select

from app.api.v1.estimates.services.forecaster import SLOTS_PER_DAY, sums_by_slot
from app.core.clock import at_local
from app.models import Movement, UnscheduledDay
from app.worker.day import Day, signed

OBSERVED = "observed"
UNPLANNED = ("unscheduled", "accepted", "unexpected")


def save_unplanned(day: Day, account_id: int, past: date) -> bool:
    """Called when a day closes, and again when the bank confirms it, because entries can come a day late."""
    if not day.feed_ok(account_id) or day.missing_rows(account_id).total:
        return False
    entries = list(day.session.scalars(select(Movement).where(
        Movement.account_id == account_id, Movement.booking_date == past, Movement.status.not_in(
            ("replaced", "not_counted", "reversed")))))
    if not entries:
        return False  # no file of this day came yet, or nothing happened. Nobody can tell, so it is no history
    unplanned = [m for m in entries if m.status in UNPLANNED and not m.is_reversal]
    if any(m.booked_at is None for m in unplanned) or any(m.status == "held" for m in entries):
        return False
    slots = sums_by_slot(at_local(past, "12:00"), [(m.booked_at, float(signed(m))) for m in unplanned], SLOTS_PER_DAY)
    row = day.session.scalar(select(UnscheduledDay).where(
        UnscheduledDay.account_id == account_id, UnscheduledDay.day == past, UnscheduledDay.source == OBSERVED))
    if row is None:
        row = UnscheduledDay(account_id=account_id, day=past, source=OBSERVED)
        day.session.add(row)
    row.slots = [round(value, 2) for value in slots]
    return True
