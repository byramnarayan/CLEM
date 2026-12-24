"""
File:    app/api/v1/estimates/learning/services/similar_cases.py
Feature: Learning (7)
Purpose: Finds a past correction that looks like this case. It works after a single correction.
Moved:   from app/estimates/learning/similar.py. Only the imports changed.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Case, Feedback

ENOUGH = 6


def likeness(case_type: str, party_id: int | None, account_id: int | None, features: dict,
             past: Feedback) -> int:
    context = past.context
    points = 3 * (context.get("type") == case_type)
    points += 3 * (party_id is not None and context.get("party_id") == party_id)
    points += account_id is not None and context.get("account_id") == account_id
    size = abs(features.get("amount_size", 0) - past.features.get("amount_size", 9))
    points += size <= 0.03  # about twice or half the amount
    points += features.get("hard_deadline") == past.features.get("hard_deadline")
    return points


def similar_correction(session: Session, case: Case, party_id: int | None) -> Feedback | None:
    changed = select(Feedback).where(
        Feedback.source == "person", Feedback.kind.in_(("critical", "advice", "dismiss")),
        Feedback.old_value != Feedback.new_value, Feedback.case_key != case.key,
    ).order_by(Feedback.id.desc()).limit(300)
    best, best_points = None, ENOUGH - 1
    for past in session.scalars(changed):
        points = likeness(case.type, party_id, case.account_id, case.features, past)
        if points > best_points:
            best, best_points = past, points
    return best
