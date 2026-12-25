"""
File:    app/api/v1/estimates/services/position_view.py
Feature: Predict cash (3)
Purpose: Cash on every account: what is confirmed, what is expected, and what the balance may look
         like.
Moved:   from app/api/views/position.py. Only the imports changed.
"""
from datetime import datetime, timedelta

from app.api.v1.estimates.services.forecaster import SLOT
from app.core.clock import at_local, zone
from app.worker.day import Day


def position_view(day: Day) -> dict:
    return {"now": day.now, "accounts": [_account(day, a.id) for a in day.reference.accounts.values()]}


def _account(day: Day, account_id: int) -> dict:
    account = day.reference.accounts[account_id]
    flows = [f for f in day.flows.values() if f.account_id == account_id]
    flows = [f for f in flows if f.due_at.astimezone(zone()).date() == day.now.astimezone(zone()).date()]
    held, missing = day.held_debits(account_id), day.missing_rows(account_id)
    return {
        "id": account.id, "name": account.name, "code": account.code, "bank": account.correspondent,
        "currency": account.currency, "balance": float(day.balance(account_id)),
        # The balance may be too high by the first amount. The others are from other days, so they need only a note.
        "held_debits": float(held["too_high"]), "earlier_debits": float(held["earlier_day"]),
        "later_debits": float(held["later_day"]),
        "figures": {name: float(value) for name, value in day.figures(account_id).items()},
        "statement": _statement(day, account_id),
        "origin": day.data_origin(account_id), "calendar": account.calendar.name if account.calendar else None,
        "by_file": day.feeds[account.feed_id].by_file,
        # While rows wait in quarantine, or the opening balance is old, the balance may leave money out.
        "missing_rows": {"plan": missing.plan, "movements": missing.movements, "total": missing.total},
        "opening_date": account.opening_balance_date, "opening_is_old": day.old_opening(account_id) is not None,
        "feed_ok": day.feed_ok(account_id), "past": _past(day, account_id), "planned": _planned(day, account_id),
        "forecast": _forecast(day, account_id),
        "flows": [{
            "id": f.id, "reference": f.reference, "party": day.reference.parties[f.counterparty_id].name,
            "direction": f.direction, "kind": f.kind, "amount": float(f.amount),
            "settled": float(f.settled_amount), "due_at": f.due_at, "settled_at": f.settled_at,
            "status": f.status, "hard_deadline": f.hard_deadline,
            "late": f.direction == "in" and f.status == "open" and day.now >= f.due_at + timedelta(
                minutes=day.reference.parties[f.counterparty_id].tolerance_minutes),
        } for f in flows],
    }


def _statement(day: Day, account_id: int) -> dict | None:
    found = day.statement_result(account_id)
    return found and {"number": found.number, "state": found.state, "reason": found.reason,
                      "answered_by": found.answered_by}


def _past(day: Day, account_id: int) -> list[dict]:
    """The real balance after each movement today."""
    balance = float(day.reference.accounts[account_id].opening_balance)
    opening = at_local(day.now.astimezone(zone()).date(), "08:00")
    points = [{"at": opening, "balance": balance}]
    for m in day.movements:
        if m.account_id != account_id or not day.counts(m):
            continue
        balance += float(day.usable(m))
        points.append({"at": max(m.seen_at, opening), "balance": round(balance, 2)})
    points.append({"at": day.now, "balance": round(balance, 2)})
    return points


def _planned(day: Day, account_id: int) -> list[dict]:
    """What happens next if late money does not arrive and everything else goes to plan."""
    balance = float(day.balance(account_id))
    steps: list[tuple[datetime, float]] = []
    for f in [*day.open_flows(account_id, "in"), *day.open_flows(account_id, "out")]:
        if f.due_at >= day.now and not day.not_confirmed(f):
            steps.append((f.due_at, float(f.remaining) * (1 if f.direction == "in" else -1)))
    forecast = day.forecasts.get(account_id)
    for slot in forecast.slots if forecast else []:
        end = datetime.fromisoformat(slot["start"]) + SLOT
        if end > day.now:
            steps.append((end, slot["middle"]))
    points = [{"at": day.now, "balance": round(balance, 2)}]
    for moment, change in sorted(steps, key=lambda s: s[0]):
        balance += change
        points.append({"at": moment, "balance": round(balance, 2)})
    return points


def _forecast(day: Day, account_id: int) -> dict | None:
    forecast = day.forecasts.get(account_id)
    return forecast and {"model": forecast.model, "made_at": forecast.made_at, "slots": forecast.slots,
                         "only_out": not day.reference.accounts[account_id].has_unscheduled,
                         "history": day.reference.days_from(account_id),
                         "history_days": len(day.reference.unscheduled.get(account_id, []))}
