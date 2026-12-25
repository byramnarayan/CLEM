"""
File:    app/api/v1/facts/services/held_entries.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The entries that do not count, and the history of every status change of a movement.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.entry_check import (
    HELD_CONFLICT,
    HELD_FUTURE,
    HELD_POSSIBLE_COPY,
    HELD_PRIOR_DAY,
    HELD_UNCLEAR,
    HELD_UNKNOWN_BANK,
    HELD_VALUE_DATE,
    WHY,
)
from app.models import Account, Event, Movement, MovementChange

HELD = "held"
REPLACED = "replaced"  # a corrected version came. This one is never checked or counted again
NOT_COUNTED = "not_counted"  # a person decided that this money must not be added
REVERSAL = "reversal"  # the bank cancelled an earlier entry. It counts when that entry counts
REVERSED = "reversed"  # it was cancelled before it ever counted
# A debit like this blocks "Wait and accept the risk".
CHECK_FIRST = (HELD_UNCLEAR, HELD_VALUE_DATE, HELD_CONFLICT, HELD_POSSIBLE_COPY, HELD_UNKNOWN_BANK)


@dataclass
class HeldEntry:
    movement: Movement
    source: str
    payload: dict

    def shown(self, account: Account) -> dict:
        m = self.movement
        return {"id": m.id, "account": account.name, "currency": account.currency, "reference": m.reference,
                "direction": m.direction, "amount": float(m.amount), "reason": m.date_state, "why": WHY[m.date_state],
                "booking_date": m.booking_date, "booked_at": m.booked_at, "value_date": m.value_date,
                "notes": m.date_notes, "source": self.source}


def read_held(session: Session) -> dict[int, HeldEntry]:
    """Held entries by the number of the movement."""
    rows = session.execute(select(Movement, Event.source, Event.payload).join(Event, Event.id == Movement.event_id)
                           .where(Movement.status == HELD).order_by(Movement.id))
    return {m.id: HeldEntry(m, source, payload) for m, source, payload in rows}


def change_status(session: Session, movement: Movement, new: str, by: str, at: datetime, reason: str) -> None:
    """The only way to change the status of a saved movement. The old one stays in the history."""
    session.add(MovementChange(movement_id=movement.id, old_status=movement.status, new_status=new, by=by, at=at,
                               reason=reason[:400]))
    movement.status = new


def held_debits(entries: list[HeldEntry], today: date) -> dict[str, Decimal]:
    """Payments that left the account but are not in its balance."""
    debits = [e.movement for e in entries if e.movement.direction == "out"]

    def total(*states: str) -> Decimal:
        return sum((m.amount for m in debits if m.date_state in states), Decimal(0))
    due_today = sum((m.amount for m in debits if m.date_state == HELD_FUTURE and m.booking_date <= today), Decimal(0))
    return {"check_first": total(*CHECK_FIRST), "too_high": total(*CHECK_FIRST) + due_today,
            "later_day": total(HELD_FUTURE) - due_today, "earlier_day": total(HELD_PRIOR_DAY)}
