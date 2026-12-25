"""
File:    app/api/v1/estimates/services/position_view.py
Feature: Predict cash (3)
Purpose: Cash on every account: what is confirmed, what is expected, and what the balance may look
         like.
Moved:   from app/api/views/position.py. Only the imports changed.
"""
from datetime import datetime, timedelta

from app.api.v1.estimates.services.forecaster import SLOT
from app.api.v1.facts.services.open_days import years_missing
from app.core.clock import at_local, zone
from app.worker.day import Day, signed


def position_view(day: Day) -> dict:
    return {"now": day.now, "accounts": [_account(day, a.id) for a in day.reference.accounts.values()]}


def _account(day: Day, account_id: int) -> dict:
    account = day.reference.accounts[account_id]
    flows = [f for f in day.flows.values() if f.account_id == account_id]
    flows = [f for f in flows if f.due_at.astimezone(zone()).date() == day.now.astimezone(zone()).date()
             or day.live and f.status in ("open", "doubt")]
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
        "holidays_missing": years_missing(account.calendar, day.today(account_id)),
        "by_file": day.feeds[account.feed_id].by_file,
        # While rows wait in quarantine, or the opening balance is old, the balance may leave money out.
        "missing_rows": {"plan": missing.plan, "movements": missing.movements, "total": missing.total},
        "opening_date": account.opening_balance_date, "opening_is_old": day.old_opening(account_id) is not None,
        "opening": _opening(day, account_id), "file": _file(day, account_id),
        "feed_ok": day.feed_ok(account_id), "past": _past(day, account_id), "planned": _planned(day, account_id),
        "forecast": _forecast(day, account_id),
        "flows": [{
            "id": f.id, "reference": f.reference, "party": day.reference.parties[f.counterparty_id].name,
            "direction": f.direction, "kind": f.kind, "amount": float(f.amount),
            "settled": float(f.settled_amount), "due_at": f.due_at, "settled_at": f.settled_at,
            "status": f.status, "hard_deadline": f.hard_deadline, "carried_from": f.carried_from,
            "late": f.direction == "in" and f.status == "open" and day.now >= f.due_at + timedelta(
                minutes=day.reference.parties[f.counterparty_id].tolerance_minutes),
        } for f in flows],
    }


def _statement(day: Day, account_id: int) -> dict | None:
    found = day.statement_result(account_id)
    return found and {"number": found.number, "state": found.state, "reason": found.reason,
                      "answered_by": found.answered_by}


def _opening(day: Day, account_id: int) -> dict | None:
    """Only in a live system: did the bank confirm the opening balance that CLEM worked out?"""
    found = day.account_days.get(account_id)
    return found and {"day": found.day, "balance": float(found.opening), "state": found.state,
                      "bank_figure": None if found.bank_figure is None else float(found.bank_figure)}


def _file(day: Day, account_id: int) -> dict | None:
    """Only in a live system: when the last file came, and if the one of today is late."""
    if not day.live:
        return None
    return {"last": day.last_files.get(account_id), "due_by": day.reference.accounts[account_id].file_due_by,
            "late": day.file_late(account_id), "today": day.file_today(account_id)}


def _past(day: Day, account_id: int) -> list[dict]:
    """The real balance after each movement today."""
    balance = float(day.opening(account_id) + sum(day.usable(m) - signed(m) for m in day.movements
                                                  if m.account_id == account_id and m.id in day.carried))
    opening = at_local(day.now.astimezone(zone()).date(), "08:00")
    points = [{"at": opening, "balance": balance}]
    for m in day.movements:
        if m.account_id != account_id or not day.counts(m) or m.id in day.carried:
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
                         "knows": forecast.covariates or [],
                         "only_out": not day.reference.accounts[account_id].has_unscheduled,
                         "history": day.reference.days_from(account_id),
                         "history_days": len(day.reference.unscheduled.get(account_id, []))}
