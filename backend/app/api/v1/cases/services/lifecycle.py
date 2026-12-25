"""
File:    app/api/v1/cases/services/lifecycle.py
Feature: Case handling (5)
Purpose: The allowed steps of a case. No case is dropped: detect, assign, investigate, resolve,
         accept.
Moved:   from app/cases/lifecycle.py. Only the imports changed.
"""
from app.core.errors import Conflict

DETECTED = "detected"
ASSIGNED = "assigned"
INVESTIGATING = "investigating"
RESOLVING = "resolving"
ACCEPTING = "accepting"
CLOSED = "closed"

NEXT_STEPS: dict[str, tuple[str, ...]] = {
    DETECTED: (ASSIGNED,),
    ASSIGNED: (INVESTIGATING, ACCEPTING, CLOSED),
    INVESTIGATING: (RESOLVING, ACCEPTING, CLOSED),
    RESOLVING: (ACCEPTING, CLOSED),
    ACCEPTING: (RESOLVING, CLOSED),  # back to resolving when the chosen fix fails
    CLOSED: (RESOLVING,),  # reopened. The history stays as it was.
}

OPEN_STEPS = tuple(step for step in NEXT_STEPS if step != CLOSED)

OWNER_ROLE = {
    "late_receipt": "treasurer",
    "duplicate": "analyst",
    "overpayment": "treasurer",
    "wrong_amount": "treasurer",
    "feed_silent": "data_owner",
    "unusual_cash": "analyst",
    "opening_differs": "senior",
    "payout_twice": "analyst",
}


def check_move(old: str, new: str) -> None:
    if new not in NEXT_STEPS[old]:
        raise Conflict(f"A case cannot move from {old} to {new}.", "wrong_step")
