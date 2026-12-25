"""
File:    app/api/v1/simulator/services/uploads.py
Feature: Demo bank (12)
Purpose: Lets the simulated bank pay the outgoing payments that came from a file.
Moved:   from app/simulator/uploads.py. Only the imports changed.
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.kind import is_live
from app.models import SimEvent


def will_settle(session: Session, payments: list[dict]) -> None:
    """Money that should come in is not simulated: load a bank movement to show that it arrived."""
    if is_live():
        return
    for p in payments:
        if p["direction"] == "out":
            session.add(SimEvent(due_at=datetime.fromisoformat(p["due_at"]), kind="settle", label=p["reference"],
                                 payload={"account": p["account"], "reference": p["reference"],
                                          "party": p["counterparty"]}, done=False))
