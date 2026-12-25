"""
File:    app/api/v1/decision/services/planner/facts.py
Feature: Decision card (4)
Purpose: Collects the facts of every account, from usable cash and approved funding, and makes one plan for each.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.api.v1.decision.services.inputs import is_late, payment_gap
from app.api.v1.decision.services.planner.account_plan import NOTHING_USED, first_gap, make_plan
from app.api.v1.estimates.services.forecaster import SLOT
from app.core.clock import at_local, zone
from app.worker.day import Day


def today_plans(day: Day, now: datetime) -> dict[int, tuple[dict, dict]]:
    """For each account its facts and its plan. The account with the earliest gap uses the shared money first."""
    facts = {a: account_facts(day, a, now) for a in day.reference.accounts}
    plans = {a: make_plan(f) for a, f in facts.items()}
    short = sorted((a for a in plans if first_gap(plans[a])), key=lambda a: (first_gap(plans[a]), a))
    used = {"borrow": 0.0, "accounts": {}}
    for account_id in short:
        if used["borrow"] or used["accounts"]:
            facts[account_id]["reserved"] = {"borrow": used["borrow"], "accounts": dict(used["accounts"])}
            plans[account_id] = make_plan(facts[account_id])
        mine = plans[account_id]["used"]
        used["borrow"] += mine["borrow"]
        for name, amount in mine["accounts"].items():
            used["accounts"][name] = used["accounts"].get(name, 0.0) + amount
    return {a: (facts[a], plans[a]) for a in facts}


def account_facts(day: Day, account_id: int, now: datetime) -> dict:
    account, ends = day.reference.accounts[account_id], day.start + timedelta(days=1)
    payments = [f for f in day.open_flows(account_id, "out") if now <= f.due_at < ends and f.kind != "funding"]
    today = now.astimezone(zone()).date()
    return {
        "account_id": account_id, "account": account.name, "currency": account.currency, "now": now.isoformat(),
        "payments": [payment_gap(day, payment, now) for payment in payments],
        "borrow_left": float(max(day.setting("borrow_limit") - day.borrowed_today(), Decimal(0))),
        "cutoffs": {name: at_local(today, _clock(day.setting(key))).isoformat()
                    for name, key in (("borrow", "borrow_cutoff"), ("own_cash", "move_cutoff"))},
        "reserved": NOTHING_USED,
        # Only for the screen. The sums above do not use these.
        "usable": float(day.balance(account_id)), "committed": float(day.figures(account_id)["committed"]),
        "late": [{"reference": f.reference, "party": day.reference.parties[f.counterparty_id].name,
                  "amount": float(f.remaining), "due_at": f.due_at.isoformat()}
                 for f in day.open_flows(account_id, "in") if f.kind != "funding" and is_late(day, f, now)],
        "events": _events(day, account_id, now, ends),
    }


def _events(day: Day, account_id: int, now: datetime, ends: datetime) -> list[dict]:
    """What still moves today when everything that is not late goes to plan."""
    found = []
    for f in [*day.open_flows(account_id, "in"), *day.open_flows(account_id, "out")]:
        if f.due_at < ends and not day.not_confirmed(f) and not (f.kind != "funding" and is_late(day, f, now)):
            found.append({"at": max(f.due_at, now).isoformat(), "label": f.reference,
                          "amount": float(f.remaining if f.direction == "in" else -f.remaining)})
    forecast = day.forecasts.get(account_id)
    for slot in forecast.slots if forecast else []:
        end = datetime.fromisoformat(slot["start"]) + SLOT
        if end > now:
            found.append({"at": end.isoformat(), "label": "Unplanned cash, forecast", "amount": slot["middle"]})
    return found


def _clock(value: Decimal) -> str:
    """A setting of 17.30 means half past five in the afternoon."""
    hours = int(value)
    return f"{hours:02d}:{round((value - hours) * 100):02d}"
