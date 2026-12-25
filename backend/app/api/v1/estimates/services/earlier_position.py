"""
File:    app/api/v1/estimates/services/earlier_position.py
Feature: Predict cash (3)
Purpose: The cash of every account on an earlier day of a live system: both balances, what the bank said about them, and
         every entry and payment of that day. It is read from the saved days, and nothing is worked out again.
"""
from datetime import date, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import AccountDay, ExpectedFlow, Movement
from app.reference_cache import reference_cache
from app.worker.earlier import check_day, limits


def earlier_position(session: Session, day: date, now: datetime) -> dict:
    check_day(day, now)
    reference, (start, end) = reference_cache.get(session), limits(day)
    days = {d.account_id: d for d in session.scalars(select(AccountDay).where(AccountDay.day == day))}
    entries, flows = {}, {}
    for m in session.scalars(select(Movement).where(Movement.counted_on == day)
                             .order_by(Movement.received_at, Movement.id)):
        entries.setdefault(m.account_id, []).append(m)
    for f in session.scalars(select(ExpectedFlow).where(or_(
            and_(ExpectedFlow.due_at >= start, ExpectedFlow.due_at < end),
            and_(ExpectedFlow.settled_at >= start, ExpectedFlow.settled_at < end))).order_by(ExpectedFlow.due_at)):
        flows.setdefault(f.account_id, []).append(f)

    def account_row(number: int, found: AccountDay) -> dict:
        account = reference.accounts[number]
        return {
            "id": number, "name": account.name, "code": account.code, "currency": account.currency,
            "opening": float(found.opening), "closing": None if found.closing is None else float(found.closing),
            "state": found.state, "correction": float(found.correction), "answered_by": found.answered_by,
            "bank_figure": None if found.bank_figure is None else float(found.bank_figure),
            "entries": [{"id": m.id, "reference": m.reference, "direction": m.direction, "amount": float(m.amount),
                         "status": m.status, "booking_date": m.booking_date, "at": m.seen_at}
                        for m in entries.get(number, [])],
            "flows": [{"id": f.id, "reference": f.reference, "party": reference.parties[f.counterparty_id].name,
                       "direction": f.direction, "amount": float(f.amount), "due_at": f.due_at, "status": f.status,
                       "settled_at": f.settled_at} for f in flows.get(number, [])]}
    return {"day": day, "accounts": [account_row(number, found) for number, found in sorted(days.items())]}
