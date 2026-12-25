"""
File:    app/api/v1/stress/services/picture.py
Feature: Stress the day (10)
Purpose: A small copy of today's planned cash. It is saved with a test, so the result can be worked
         out again later.
Moved:   from app/stress/picture.py. Only the imports changed.
"""
from datetime import timedelta

from app.api.v1.decision.services.inputs import is_late
from app.models import ExpectedFlow
from app.worker.day import Day


def take_picture(day: Day) -> dict:
    """Only planned cash: balances now, and money that is still expected today."""
    ends = day.start + timedelta(days=1)
    flows = [f for f in day.flows.values() if f.status == "open" and f.due_at < ends
             and not day.not_confirmed(f)]  # approved money that nobody can see is not planned cash
    return {
        "now": day.now.isoformat(),
        "realistic_share": str(day.setting("realistic_loss_share")),
        "accounts": [{
            "id": a.id, "name": a.name, "currency": a.currency, "balance": str(day.balance(a.id)),
            "feed": day.feeds[a.feed_id].code, "feed_name": day.feeds[a.feed_id].name, "feed_ok": day.feed_ok(a.id),
        } for a in day.reference.accounts.values()],
        "flows": [{
            "id": f.id, "reference": f.reference, "account_id": f.account_id, "direction": f.direction,
            "party": day.reference.parties[f.counterparty_id].name, "kind": f.kind, "amount": str(f.remaining),
            "due_at": f.due_at.isoformat(), "late": is_late(day, f, day.now), "fixed": f.hard_deadline,
            "comes_from": _other_half(f, flows),
        } for f in flows],
    }


def _other_half(flow: ExpectedFlow, flows: list[ExpectedFlow]) -> str | None:
    """Cash we move between our own accounts can only arrive if it first leaves the other account."""
    if flow.kind != "funding" or flow.direction != "in":
        return None
    name = f"{flow.reference}-OUT"
    return name if any(f.reference == name for f in flows) else None
