"""
File:    app/api/v1/decision/services/planner/saved_plans.py
Feature: Decision card (4)
Purpose: Saves a new version of a plan only when something that people decide on has changed. Used only while the plan
         decides (the setting "One plan for each account decides").
"""
from datetime import datetime

from app.api.v1.decision.services.planner.account_plan import at_risk, main_row, make_plan, rank
from app.api.v1.decision.services.planner.facts import today_plans
from app.models import Case, Plan, PlanCase
from app.worker.day import Day

DECIDED_ON = ("advice", "option", "amount", "shortfall", "decide_by", "committed_funding", "not_confirmed", "groups")
FUNDING_CASES = ("late_receipt", "unusual_cash")


def funding_cases(day: Day, account_id: int) -> list[Case]:
    """The open cases that late or unusual money on this account belongs to."""
    return [c for c in day.open_cases() if c.account_id == account_id and c.type in FUNDING_CASES
            and not c.key.startswith("extra_funding:")]


def save_plans(day: Day, now: datetime) -> dict[int, dict]:
    """The plans of today by account. Payments without a risk need no saved plan."""
    plans = {}
    for account_id, (facts, plan) in today_plans(day, now).items():
        plans[account_id] = plan
        cases, last = [c.id for c in funding_cases(day, account_id)], day.plans.get(account_id)
        if last is None and not (cases and any(at_risk(r) for r in plan["payments"])):
            continue
        if last and signature(last.result) == signature(plan) and set(cases) <= day.plan_cases.get(last.id, set()):
            continue
        row = Plan(account_id=account_id, version=last.version + 1 if last else 1, made_at=now,
                   headline=headline(plan)[:200], facts=facts, result=plan)
        day.session.add(row)
        day.session.flush()  # its number is needed for the links
        day.session.add_all(PlanCase(plan_id=row.id, case_id=c) for c in cases)
        day.plans[account_id], day.plan_cases[row.id] = row, set(cases)
    return plans


def signature(plan: dict) -> list:
    """What people decide on. The chance moves every minute, so it alone does not make a new version."""
    def moment(text: str | None):
        return text and datetime.fromisoformat(text)
    rows = []
    for row in plan["payments"]:
        result = row["result"]
        if at_risk(row):
            values = [moment(result.get(f)) if f == "decide_by" else result.get(f) for f in DECIDED_ON]
            rows.append([row["inputs"]["payment"]["id"], *values, next(
                (o.get("parts") for o in result["options"] if o["id"] == "plan"), None)])
    return rows


def case_inputs(plan: dict) -> dict | None:
    """The facts for the card of every case on this account, so two cases never show two different loans."""
    row = main_row(plan)
    return row and row["inputs"]


def headline(plan: dict) -> str:
    risky = sorted((r for r in plan["payments"] if at_risk(r)), key=rank)
    return risky[0]["result"]["headline"] if risky else "No payment is at risk."


def rebuilt(plan: Plan) -> dict:
    return make_plan(plan.facts)
