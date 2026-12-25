"""
File:    app/api/v1/decision/services/planner/sources.py
Feature: Decision card (4)
Purpose: What can fix one gap, the cheapest first. Each source has its own cut-off and its own time to decide. What
         cannot be used stays on the list with the reason.
"""
from datetime import datetime, timedelta

from app.api.v1.decision.services.cost_calculator import funding_options
from app.api.v1.decision.services.funding_plan import combine, plan_label
from app.core.clock import show_time

READY = {"borrow": "funding_minutes", "own_cash": "move_minutes"}  # the setting with the time until the money is there


def plan_options(amount: float, inputs: dict) -> tuple[list[dict], dict | None]:
    """The options, and the best mix that was found when no option can cover the gap."""
    settings = {**inputs["settings"], "borrow_limit": inputs["borrow_left"]}
    options = [_checked(o, inputs) for o in funding_options(amount, inputs["spare_cash"], settings, inputs["currency"])]
    can_borrow = _why_not("borrow", inputs) is None
    limited = {**inputs, "settings": settings if can_borrow else {**settings, "borrow_limit": 0},
               "sources": inputs["sources"] if _why_not("own_cash", inputs) is None else []}
    options += _delay_alone(amount, limited)
    mix = None
    if not any(o["available"] for o in options):  # several sources together only when no single one is enough
        mix = combine(amount, limited)
        if mix["parts"] and not mix["missing"]:
            options.append(_as_option(mix, amount, inputs))
    return sorted(options, key=lambda o: (not o["available"], o["cost_if_needed"], len(o.get("parts", "1")))), mix


def usual_decide_by(inputs: dict) -> datetime:
    """When there is nothing to choose, people still need the usual time."""
    return decide_by("borrow", inputs)


def decide_by(kind: str, inputs: dict, leaves_at: str | None = None) -> datetime:
    """The last safe moment: before the money must be on its way, and before the source closes."""
    settings, due = inputs["settings"], datetime.fromisoformat(inputs["payment"]["due_at"])
    approval = timedelta(minutes=settings["approval_minutes"])
    if kind == "delay":  # the bank only has to hold the other payment back
        return datetime.fromisoformat(leaves_at) - approval
    last = due - approval - timedelta(minutes=settings[READY[kind]] + settings["confirm_minutes"])
    return min(last, datetime.fromisoformat(inputs["cutoffs"][kind]) - approval)


def _why_not(kind: str, inputs: dict) -> str | None:
    now, due = datetime.fromisoformat(inputs["now"]), datetime.fromisoformat(inputs["payment"]["due_at"])
    closes = datetime.fromisoformat(inputs["cutoffs"][kind])
    if now > closes:
        return f"The last time for this was {show_time(closes)}"
    if now + timedelta(minutes=inputs["settings"][READY[kind]]) > due:
        return "The money would now come after the deadline"
    return None


def _checked(option: dict, inputs: dict) -> dict:
    why = _why_not(option["id"], inputs) if option["available"] else None
    return {**option, **({"available": False, "why_not": why} if why else {}),
            "decide_by": decide_by(option["id"], inputs).isoformat()}


def _delay_alone(amount: float, inputs: dict) -> list[dict]:
    """One payment that may leave later, and that is large enough by itself. Only the cheapest one."""
    found = []
    for payment in inputs["delays"]:
        if payment["amount"] >= amount:
            one = combine(amount, {**inputs, "delays": [payment], "sources": [],
                                   "settings": {**inputs["settings"], "borrow_limit": 0}})
            if one["parts"] and not one["missing"]:
                found.append(_as_option(one, amount, inputs))
    return sorted(found, key=lambda o: o["cost_if_needed"])[:1]


def _as_option(mix: dict, amount: float, inputs: dict) -> dict:
    leaves = {d["id"]: d["due_at"] for d in inputs["delays"]}
    parts = [{**p, "decide_by": decide_by(p["kind"], inputs, leaves.get(p.get("flow_id"))).isoformat()}
             for p in mix["parts"]]
    first = min(datetime.fromisoformat(p["decide_by"]) for p in parts)
    return {"id": "plan", "label": plan_label(parts, amount, inputs["currency"]), "cost_if_needed": mix["cost"],
            "cost_if_not_needed": mix["cost"], "available": True, "why_not": None, "parts": parts,
            "decide_by": first.isoformat()}
