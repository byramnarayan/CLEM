"""
File:    app/api/v1/decision/services/plan_facts.py
Feature: Decision card (4)
Purpose: Collects what a combined plan may use. It is saved with the card, like every other fact.
Moved:   from app/decision/plan/facts.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.models import ExpectedFlow
from app.worker.day import Day


def spare_accounts(day: Day, account_id: int) -> list[dict]:
    """Cash we can move from each of our other accounts in the same currency, the most first."""
    mine, found = day.reference.accounts[account_id], []
    for other in day.reference.accounts.values():
        if other.id == mine.id or other.currency != mine.currency or not other.may_move or not day.feed_ok(other.id) \
                or day.missing_rows(other.id).movements or day.old_opening(other.id) \
                or day.opening_problem(other.id) or day.file_late(other.id):
            continue
        # The account keeps its safety buffer, its own minimum balance and enough for all its own payments.
        leaving = sum((f.remaining for f in day.open_flows(other.id, "out")), Decimal(0))
        spare = day.balance(other.id) - leaving - day.setting("cash_buffer") - (other.minimum_balance or 0)
        forecast = day.forecasts.get(other.id)
        if forecast:  # plan for the low end of the forecast
            spare += Decimal(str(round(min(0.0, sum(s["low"] for s in forecast.slots)), 2)))
        if spare > 0:
            found.append({"account": other.name, "account_id": other.id, "amount": float(spare)})
    return sorted(found, key=lambda s: -s["amount"])


def flexible_payments(day: Day, payment: ExpectedFlow, now: datetime) -> list[dict]:
    """Payments that could leave later instead. Never one with a fixed deadline or no agreed late charge."""
    stopped = {i.reference for i in day.instructions if i.status in ("flagged", "held")}
    return [{
        "id": f.id, "reference": f.reference, "party": day.reference.parties[f.counterparty_id].name,
        "amount": float(f.remaining), "late_charge": float(f.late_charge), "due_at": f.due_at.isoformat(),
    } for f in day.open_flows(payment.account_id, "out")
        if not f.hard_deadline and f.late_charge is not None and f.kind != "funding" and f.id != payment.id
        and now < f.due_at <= payment.due_at and f.reference not in stopped]


def cash_after(day: Day, payment: ExpectedFlow, now: datetime) -> list[dict]:
    """Planned cash on this account later today. It tells if a delayed payment can still be paid today."""
    ends, moves = day.start + timedelta(days=1), []
    for flow in day.flows.values():
        if flow.account_id != payment.account_id or flow.status != "open" or not payment.due_at < flow.due_at < ends:
            continue
        coming = flow.direction == "in"
        wait = day.reference.parties[flow.counterparty_id].tolerance_minutes if coming else 0
        if not coming or day.feed_ok(flow.account_id):  # money that nobody can see is not counted
            moves.append({"at": (flow.due_at + timedelta(minutes=wait)).isoformat(),
                          "amount": float(flow.remaining if coming else -flow.remaining)})
    return sorted(moves, key=lambda m: (datetime.fromisoformat(m["at"]), -m["amount"]))
