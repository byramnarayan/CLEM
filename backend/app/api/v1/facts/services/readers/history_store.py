"""
File:    app/api/v1/facts/services/readers/history_store.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Saves past receipts and past unplanned cash from a file. Only the arrival chance and the forecast use them.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.upload.check import SLOTS, delay_key
from app.models import ReceiptHistory, UnscheduledDay
from app.models.reference import LOADED


def loaded_history(session: Session, kind: str) -> dict[str, dict]:
    """What earlier files brought, with the same names and values as the checks give."""
    if kind == "past_delays":
        rows = session.scalars(select(ReceiptHistory).where(ReceiptHistory.source == LOADED))
        return {delay_key(r.counterparty_id, r.due_at, r.amount): {"delay": r.delay_minutes} for r in rows}
    days = session.scalars(select(UnscheduledDay).where(UnscheduledDay.source == LOADED))
    return {f"slot:{d.account_id}:{d.day}:{SLOTS[n]}": {"amount": f"{Decimal(str(value)):.2f}"}
            for d in days for n, value in enumerate(d.slots) if value is not None}


def same_history(before: dict, new: dict) -> bool:
    return all(new[name] == value for name, value in before.items())


def save_history(session: Session, kind: str, new: list[NormalEvent]) -> set[int]:
    """Returns the accounts whose forecast must be made again."""
    if kind == "past_delays":
        session.add_all(ReceiptHistory(
            counterparty_id=e.payload["party_id"], due_at=datetime.fromisoformat(e.payload["due_at"]),
            delay_minutes=e.payload["delay"], amount=Decimal(e.payload["amount"]), source=LOADED) for e in new)
        return set()
    days = {(d.account_id, d.day): d for d in session.scalars(
        select(UnscheduledDay).where(UnscheduledDay.source == LOADED))}
    for e in new:
        place = (e.payload["account_id"], date.fromisoformat(e.payload["day"]))
        if place not in days:
            days[place] = UnscheduledDay(account_id=place[0], day=place[1], slots=[None] * len(SLOTS), source=LOADED)
            session.add(days[place])
        slots = list(days[place].slots)
        slots[e.payload["slot"]] = float(e.payload["amount"])
        days[place].slots = slots  # a new list, so the database sees the change
    return {e.payload["account_id"] for e in new}
