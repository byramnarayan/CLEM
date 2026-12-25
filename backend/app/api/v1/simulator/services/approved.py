"""
File:    app/api/v1/simulator/services/approved.py
Feature: Demo bank (12)
Purpose: How the simulated bank reacts after two people approve something. In a real bank, these
         answers would come from the funding desk and the payment queue. In a live system nothing happens here:
         only a real bank record shows that money moved.
Moved:   from app/simulator/approved.py. Only the imports changed.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.simulator.services.day_plan import cash, instruction
from app.core.kind import is_live
from app.models import ExpectedFlow, SimEvent


def bank_answers_funding(session: Session, at: datetime, account: str, source: str | None,
                         amount: Decimal, reference: str) -> None:
    if is_live():
        return
    session.add(SimEvent(due_at=at, kind="cash", label=reference, done=False,
                         payload=cash(account, "in", str(amount), reference, "Our bank")))
    if source:
        name = f"{reference}-OUT"
        session.add(SimEvent(due_at=at, kind="cash", label=name, done=False,
                             payload=cash(source, "out", str(amount), name, "Our bank")))


def bank_answers_delay(session: Session, reference: str, new_time: datetime) -> None:
    """The bank's payment queue now sends this payment later."""
    if is_live():
        return
    waiting = select(SimEvent).where(SimEvent.kind == "settle", SimEvent.label == reference, SimEvent.done.is_(False))
    for event in session.scalars(waiting):
        event.due_at = new_time


def bank_answers_hold(session: Session, at: datetime, account: str, planned: ExpectedFlow,
                      party: str) -> None:
    """The sender finds the mistake and sends a corrected payment."""
    if is_live():
        return
    session.add(SimEvent(due_at=at, kind="instruction", label=f"{planned.reference} corrected", done=False,
                         payload=instruction(account, str(planned.remaining), planned.reference, party,
                                             planned.due_at, planned.hard_deadline)))
