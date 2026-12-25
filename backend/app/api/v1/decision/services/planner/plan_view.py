"""
File:    app/api/v1/decision/services/planner/plan_view.py
Feature: Decision card (4)
Purpose: Builds what the plan screen shows. While the plan does not decide yet, the same screen is a preview.
"""
from copy import deepcopy
from datetime import datetime

from app.api.v1.decision.services.planner.account_plan import DUE_NOW, at_risk, make_plan, rank
from app.api.v1.decision.services.planner.facts import today_plans
from app.api.v1.decision.services.planner.saved_plans import funding_cases, headline
from app.core.errors import NotFound
from app.worker.day import Day

# "amount" of the advice is not here: on this screen, "amount" is what the payment itself needs.
SHOWN = ("advice", "headline", "option", "shortfall", "chance", "chance_used", "groups", "break_even",
         "cost_of_failing", "expected_loss", "avoidable_loss", "decide_by", "options", "notes", "committed_funding",
         "not_confirmed", "missing")


def all_plans(day: Day) -> dict:
    """Every account, the one that needs people most first. An account where no payment is at risk is always last."""
    rows = [_shown(day, facts, plan) for facts, plan in today_plans(day, day.now).values()]
    rows.sort(key=lambda r: (r["order"], -max((x["amount"] for x in r["late"]), default=0), r["account"]))
    return {"now": day.now, "on": day.planner_on, "plans": rows}


def one_plan(day: Day, account_id: int) -> dict:
    return {"now": day.now, "on": day.planner_on, **_shown(day, *_find(day, account_id))}


def what_if_plan(day: Day, account_id: int, arrives: list[str], missing: list[str]) -> dict:
    """The same plan with other facts about the receipts. Nothing is saved."""
    facts = deepcopy(_find(day, account_id)[0])
    for payment in facts["payments"]:
        for receipt in payment["receipts"]:
            if receipt["label"] in arrives:
                receipt["late"] = False
            elif receipt["label"] in missing:
                receipt |= {"late": True, "chance": 0.0, "low": 0.0, "high": 0.0}
    for receipt in facts["late"]:
        receipt["arrives"] = receipt["reference"] in arrives
    return {"now": day.now, "on": day.planner_on, "trial": True, **_shown(day, facts, make_plan(facts))}


def plan_lines(day: Day) -> list[dict]:
    """The three figures of each account and its first payment at risk, for other screens."""
    lines = []
    for plan in all_plans(day)["plans"]:
        figures = day.figures(plan["account_id"])
        first = next((p for p in plan["payments"] if p["rank"] == 1), None)
        lines.append({
            "account_id": plan["account_id"], "account": plan["account"], "currency": plan["currency"],
            "headline": plan["headline"], **{k: float(figures[k]) for k in ("usable", "under_review", "committed")},
            "payment": first and {"reference": first["reference"], "due_at": first["due_at"],
                                  "shortfall": first["shortfall"], "decide_by": first["decide_by"]}})
    return lines


def _find(day: Day, account_id: int) -> tuple[dict, dict]:
    if account_id not in day.reference.accounts:
        raise NotFound("This account")
    return today_plans(day, day.now)[account_id]


def _shown(day: Day, facts: dict, plan: dict) -> dict:
    account_id, saved = facts["account_id"], day.plans.get(facts["account_id"]) if day.planner_on else None
    risky = [r for r in plan["payments"] if at_risk(r)]
    needed = {name for r in risky for group in r["result"]["groups"] for name in group}
    return {
        **plan_shown(plan), "headline": headline(plan), "version": saved.version if saved else None,
        "order": min(map(rank, risky)) if risky else (3, 0.0, 0.0),
        "usable": facts["usable"], "committed": facts["committed"],
        "late": [{**r, "needed": r["reference"] in needed} for r in facts["late"]],
        "cases": [{"id": c.id, "title": c.title, "step": c.step} for c in funding_cases(day, account_id)],
        "timeline": _timeline(facts)}


def plan_shown(plan: dict) -> dict:
    """The payments in time order, each with its place in the ranking."""
    order = sorted((r for r in plan["payments"] if at_risk(r)), key=rank)
    return {"account_id": plan["account_id"], "account": plan["account"], "currency": plan["currency"], "payments": [{
        **row["inputs"]["payment"], **{name: row["result"].get(name) for name in SHOWN}, "at_risk": at_risk(row),
        "history": [{name: fact[name] for name in ("party", "history", "history_cases")}
                    for fact in row["inputs"]["arrival_facts"] if fact.get("history")],
        "forecast_history": row["inputs"].get("forecast_history"),
        "due_now": row["result"]["advice"] in DUE_NOW, "rank": order.index(row) + 1 if row in order else None,
    } for row in plan["payments"]]}


def _timeline(facts: dict) -> dict:
    """The balance through the rest of the day, when no late receipt comes and when all of them come now."""
    late = sum(r["amount"] for r in facts["late"] if not r.get("arrives"))
    here = sum(r["amount"] for r in facts["late"] if r.get("arrives"))
    without, with_all = facts["usable"] + here, facts["usable"] + here + late
    points = [{"at": facts["now"], "label": "Now", "amount": 0.0, "without_late": without, "with_late": with_all}]
    for event in sorted(facts["events"], key=lambda e: datetime.fromisoformat(e["at"])):
        without, with_all = round(without + event["amount"], 2), round(with_all + event["amount"], 2)
        points.append({**event, "without_late": without, "with_late": with_all})
    return {"points": points}
