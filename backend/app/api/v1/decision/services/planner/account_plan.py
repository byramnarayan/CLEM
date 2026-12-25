"""
File:    app/api/v1/decision/services/planner/account_plan.py
Feature: Decision card (4)
Purpose: One plan for one account: every payment that late money can hurt, in time order. It covers the first gap, then
         works out the next. No database and no AI here: the same facts always give the same plan.
"""
from datetime import datetime

from app.api.v1.decision.services.advice_rules import ACT, CHECK_FUNDING, NO_ADVICE, NONE, decide

DUE_NOW = (ACT, NO_ADVICE, CHECK_FUNDING)  # a person has something to do at once
NOTHING_USED = {"borrow": 0.0, "accounts": {}}


def make_plan(facts: dict) -> dict:
    """`facts` is what planner/facts.py collects. It is saved with the plan, so the plan can be built again."""
    used = {"borrow": facts["reserved"]["borrow"], "accounts": dict(facts["reserved"]["accounts"])}
    covered, delayed, rows = 0.0, set(), []
    for raw in facts["payments"]:
        inputs = _with_plan(raw, facts, covered, used, delayed)
        result = decide(inputs)
        if result["shortfall"] > 0:
            covered = round(covered + result["shortfall"], 2)
            _use(result, inputs, used, delayed)
        rows.append({"inputs": inputs, "result": result})
    mine = {"borrow": used["borrow"] - facts["reserved"]["borrow"],
            "accounts": {k: v - facts["reserved"]["accounts"].get(k, 0) for k, v in used["accounts"].items()}}
    return {"account_id": facts["account_id"], "account": facts["account"], "currency": facts["currency"],
            "now": facts["now"], "payments": rows, "used": mine}


def _with_plan(raw: dict, facts: dict, covered: float, used: dict, delayed: set[int]) -> dict:
    """The facts of one payment, after the gaps of the payments before it are covered."""
    sources = [{**s, "amount": round(s["amount"] - used["accounts"].get(str(s["account_id"]), 0), 2)}
               for s in raw["sources"]]
    sources = sorted((s for s in sources if s["amount"] > 0), key=lambda s: -s["amount"])
    return {**raw, "joint": True, "covered": covered, "certain": round(raw["certain"] + covered, 2),
            "sources": sources,
            "spare_cash": sources[0] if sources else {"account": None, "account_id": None, "amount": 0.0},
            "borrow_left": max(0.0, round(facts["borrow_left"] - used["borrow"], 2)), "cutoffs": facts["cutoffs"],
            "delays": [d for d in raw["delays"] if d["id"] not in delayed]}


def _use(result: dict, inputs: dict, used: dict, delayed: set[int]) -> None:
    """The same money cannot fix two gaps. The payment that is due first gets it."""
    best = next((o for o in result["options"] if o["available"] and o["id"] != "wait"), None)
    if best is None:
        return
    amount = result["shortfall"]
    for part in best.get("parts") or [{"kind": best["id"], "amount": amount,
                                       "account_id": inputs["spare_cash"]["account_id"]}]:
        if part["kind"] == "borrow":
            used["borrow"] = round(used["borrow"] + part["amount"], 2)
        elif part["kind"] == "own_cash":
            name = str(part["account_id"])
            used["accounts"][name] = round(used["accounts"].get(name, 0) + part["amount"], 2)
        else:
            delayed.add(part["flow_id"])


def at_risk(row: dict) -> bool:
    return row["result"]["advice"] != NONE


def main_row(plan: dict) -> dict | None:
    """The payment that the cases of this account are about: the first one that is short, or that waits for money that
    nobody can see."""
    rows = plan["payments"]
    return (next((r for r in rows if r["result"]["shortfall"] > 0), None)
            or next((r for r in rows if at_risk(r)), None) or next(iter(rows), None))


def rank(row: dict) -> tuple:
    """First what must be decided now, then the largest loss that people can still avoid, then the earliest time."""
    result = row["result"]
    if not at_risk(row):
        return 2, 0.0, row["inputs"]["payment"]["due_at"]
    decide_by = result["decide_by"] or row["inputs"]["payment"]["due_at"]
    return (0 if result["advice"] in DUE_NOW else 1, -result.get("avoidable_loss", 0.0),
            datetime.fromisoformat(decide_by).timestamp())


def first_gap(plan: dict) -> str | None:
    return next((r["inputs"]["payment"]["due_at"] for r in plan["payments"] if r["result"]["shortfall"] > 0), None)
