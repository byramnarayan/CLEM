"""
File:    app/api/v1/settings/services/clean_history.py
Feature: Settings
Purpose: A payout that is planned now was unplanned cash before. After a person confirms the matching past entries, the
         forecast leaves them out. Otherwise the same money would be planned and forecast.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.repeating import planned_on
from app.core.errors import Conflict, NotFound
from app.models import Account, RepeatingPayment, UnscheduledDay, User
from app.models.reference import MADE_UP

FIRST_SLOT, SLOTS = 8, 20  # the half hours from 08:00 to 17:30


def _slot(clock: str) -> int:
    hour, minute = map(int, clock.split(":"))
    return (hour - FIRST_SLOT) * 2 + minute // 30


def _clock(slot: int) -> str:
    return f"{FIRST_SLOT + slot // 2:02d}:{slot % 2 * 30:02d}"


def matching_past(session: Session, payout: RepeatingPayment) -> list[dict]:
    """The past half hours that hold at least this amount, on a day of the payout and close to its time."""
    account, usual = session.get(Account, payout.account_id), _slot(payout.at_time)
    signed = float(payout.amount) * (1 if payout.direction == "in" else -1)
    known, found = {c["day"] for c in payout.cleaned}, {}
    rows = session.scalars(select(UnscheduledDay).where(
        UnscheduledDay.account_id == account.id, UnscheduledDay.source != MADE_UP).order_by(UnscheduledDay.day))
    for row in rows:
        if row.day.isoformat() in known or not planned_on(payout, account, row.day, past=True):
            continue
        for slot in (usual, usual - 1, usual + 1):  # the usual half hour first
            value = float(row.slots[slot] or 0) if 0 <= slot < min(SLOTS, len(row.slots)) else 0.0
            if value * signed > 0 and abs(value) >= abs(signed):
                found[row.day.isoformat()] = {"day": row.day.isoformat(), "slot": slot, "time": _clock(slot),
                                              "amount": signed, "all": value}
                break
    return list(found.values())


def clean(session: Session, user: User, payout_id: int, days: list[str]) -> int:
    need(user, "load_files")
    payout = session.get(RepeatingPayment, payout_id)
    if payout is None:
        raise NotFound("This payout")
    found = {m["day"]: m for m in matching_past(session, payout)}
    if not days or not set(days) <= set(found):
        raise Conflict("The history changed. Look at the list again.", "answered")
    payout.cleaned = [*payout.cleaned, *({k: found[d][k] for k in ("day", "slot", "amount")} for d in sorted(days))]
    payout.cleaned_by = user.name
    return len(days)
