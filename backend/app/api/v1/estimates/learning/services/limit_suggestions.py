"""
File:    app/api/v1/estimates/learning/services/limit_suggestions.py
Feature: Learning (7)
Purpose: Suggests a longer wait for a bank when people keep saying its late receipts are false
         alarms.
Moved:   from app/estimates/learning/limits.py. Only the imports changed.
"""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import real_now
from app.core.errors import Conflict
from app.models import Counterparty, Feedback, LimitSuggestion, User
from app.reference_cache import Reference, reference_cache

ENOUGH_DISMISSALS = 3
LOWEST, HIGHEST = 5, 60


def suggest_limits(session: Session, reference: Reference) -> list[LimitSuggestion]:
    already = {s.counterparty_id: s for s in session.scalars(
        select(LimitSuggestion).order_by(LimitSuggestion.id))}
    counts: dict[int, int] = defaultdict(int)
    for row in session.scalars(select(Feedback).where(
            Feedback.kind == "dismiss", Feedback.reason_code == "false_alarm")):
        party_id = row.context.get("party_id")
        last = already.get(party_id)
        if party_id and (last is None or row.at > (last.decided_at or last.made_at)):
            counts[party_id] += 1
    made = []
    for party_id, count in counts.items():
        party = session.get(Counterparty, party_id)
        last = already.get(party_id)
        if count < ENOUGH_DISMISSALS or party is None or (last and last.status == "pending"):
            continue
        delays = sorted(reference.delays.get(party_id, []))
        # Long enough that nine in ten of this bank's receipts arrive before the alarm.
        usual = delays[int(len(delays) * 0.9)] if delays else party.tolerance_minutes + 10
        new = min(max(usual, party.tolerance_minutes + 5, LOWEST), HIGHEST)
        if new <= party.tolerance_minutes:
            continue
        made.append(LimitSuggestion(
            counterparty_id=party_id, old_minutes=party.tolerance_minutes, new_minutes=new,
            evidence=f"{count} late receipts from {party.name} were dismissed as false alarms. "
                     f"Nine in ten of its past receipts came within {usual} minutes.",
            status="pending", made_at=real_now()))
    session.add_all(made)
    return made


def answer_suggestion(session: Session, user: User, suggestion_id: int, accept: bool) -> None:
    row = session.get(LimitSuggestion, suggestion_id)
    if row is None or row.status != "pending":
        raise Conflict("This suggestion was already answered.")
    row.status = "accepted" if accept else "rejected"
    row.decided_by, row.decided_at = user.name, real_now()
    if accept:
        session.get(Counterparty, row.counterparty_id).tolerance_minutes = row.new_minutes
        reference_cache.changed(session)
