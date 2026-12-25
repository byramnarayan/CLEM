"""
File:    app/api/v1/decision/services/planner/compare.py
Feature: Decision card (4)
Purpose: The card for each case beside the plan for its account, on the same facts. It lists every difference, so people
         can decide if the plan may take over. It saves nothing and changes nothing.
"""
from datetime import datetime

from app.api.v1.decision.services.advice_rules import decide
from app.api.v1.decision.services.inputs import funding_inputs
from app.api.v1.decision.services.planner.account_plan import at_risk
from app.api.v1.decision.services.planner.facts import today_plans
from app.api.v1.decision.services.planner.saved_plans import funding_cases
from app.core.clock import show_time
from app.core.money import exact_money
from app.worker.day import Day

NOTHING = "Nothing"


def compare(day: Day) -> dict:
    plans, rows = today_plans(day, day.now), []
    for account_id, (facts, plan) in plans.items():
        cases = funding_cases(day, account_id)
        old = _old_card(day, account_id) if cases else None
        risky = {r["inputs"]["payment"]["id"]: (r["inputs"]["payment"], r["result"])
                 for r in plan["payments"] if at_risk(r)}
        found = []
        if old and old[0] and (old[1]["advice"] != "no_action" or old[0]["id"] in risky):
            payment, card = old
            _, new = risky.pop(payment["id"], (None, None))
            before, after = _words(card, facts["currency"]), _words(new, facts["currency"])
            found += [{"payment": payment["reference"], "what": name, "card": before[name], "plan": after[name]}
                      for name in before if before[name] != after[name]]
        for payment, result in risky.values():
            found.append({"payment": payment["reference"], "what": "Shown at all", "card": NOTHING,
                          "plan": f"{result['headline'].rstrip('.')}. Gap "
                                  f"{exact_money(result['shortfall'], facts['currency'])}"})
        if len(cases) > 1:
            found.append({"payment": "", "what": "Number of plans for one problem", "card": f"{len(cases)} cards",
                          "plan": "1 plan"})
        rows.append({"account_id": account_id, "account": facts["account"], "cases": [c.id for c in cases],
                     "same": not found, "differences": found})
    return {"now": day.now, "on": day.planner_on, "accounts": rows}


def _old_card(day: Day, account_id: int) -> tuple[dict | None, dict]:
    inputs = funding_inputs(day, account_id, day.now)
    return inputs["payment"], decide(inputs)


def _words(result: dict | None, currency: str) -> dict[str, str]:
    if result is None:
        result = {"advice": "no_action", "headline": "No action needed", "shortfall": 0, "options": []}
    best = next((o for o in result["options"] if o["available"] and o["id"] != "wait"), None)
    decide_by, used = result.get("decide_by"), result.get("chance_used")
    return {
        "Advice": result["advice"].replace("_", " ").capitalize(),
        "Gap": exact_money(result["shortfall"], currency),
        "Cheapest fix": best["label"] if best else NOTHING,
        "Cost of the fix": exact_money(best["cost_if_needed"], currency) if best else NOTHING,
        "Careful chance of a shortfall": NOTHING if used is None else f"{used * 100:.1f}%",
        "Decide by": show_time(datetime.fromisoformat(decide_by)) if decide_by else NOTHING,
    }
