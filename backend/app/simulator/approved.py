"""How the simulated bank reacts after two people approve something.

In a real bank, these answers would come from the funding desk and the payment queue.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import ExpectedFlow, SimEvent
from app.simulator.day_plan import cash, instruction


def bank_answers_funding(session: Session, at: datetime, account: str, source: str | None,
                         amount: Decimal, reference: str) -> None:
    session.add(SimEvent(due_at=at, kind="cash", label=reference, done=False,
                         payload=cash(account, "in", str(amount), reference, "Our bank")))
    if source:
        name = f"{reference}-OUT"
        session.add(SimEvent(due_at=at, kind="cash", label=name, done=False,
                             payload=cash(source, "out", str(amount), name, "Our bank")))


def bank_answers_hold(session: Session, at: datetime, account: str, planned: ExpectedFlow,
                      party: str) -> None:
    """The sender finds the mistake and sends a corrected payment."""
    session.add(SimEvent(due_at=at, kind="instruction", label=f"{planned.reference} corrected", done=False,
                         payload=instruction(account, str(planned.remaining), planned.reference, party,
                                             planned.due_at, planned.hard_deadline)))
