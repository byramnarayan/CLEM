"""
File:    app/api/v1/cases/services/case_rows.py
Feature: Case handling (5)
Moved:   from app/api/views/common.py. Only the imports changed.
"""
from app.models import Case, User
from app.reference_cache import Reference

TYPE_NAMES = {
    "late_receipt": "Late receipt",
    "duplicate": "Possible duplicate",
    "overpayment": "More money than expected",
    "wrong_amount": "Wrong amount",
    "feed_silent": "Silent feed",
    "unusual_cash": "Unusual cash",
    "opening_differs": "Bank has another balance",
    "payout_twice": "Payment planned twice",
}


def person(user: User | None) -> dict | None:
    return user and {"id": user.id, "name": user.name, "role": user.role, "username": user.username}


def case_row(reference: Reference, case: Case, card) -> dict:
    account = reference.accounts.get(case.account_id) if case.account_id else None
    return {
        "id": case.id,
        "type": case.type,
        "type_name": TYPE_NAMES[case.type],
        "title": case.title,
        "step": case.step,
        "critical": case.critical,
        "critical_by": case.critical_by,
        "priority": float(case.priority),
        "owner": person(reference.users[case.owner_id]),
        "account": account and account.name,
        "currency": account.currency if account else "USD",
        "clock_ends_at": case.clock_ends_at,
        "clock_label": case.clock_label,
        "escalated": case.escalated,
        "opened_at": case.opened_at,
        "closed_at": case.closed_at,
        "advice": card and card.advice,
        "headline": card and card.headline,
        "shortfall": card.result["shortfall"] if card else None,
    }
