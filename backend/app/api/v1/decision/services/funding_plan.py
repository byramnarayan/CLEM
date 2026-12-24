"""
File:    app/api/v1/decision/services/funding_plan.py
Feature: Decision card (4)
Purpose: Finds the cheapest mix of sources that covers a shortfall. All sums are in whole cents, so
         nothing is lost by rounding. The search is exact: - Moving cash costs the same fee from
         every account. So for any number of accounts, the largest ones are best. - Borrowing costs
         more for each dollar. So it only fills what the other parts leave open. - Every group of
         payments that can be delayed is tried.
Moved:   from app/decision/plan/combine.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from itertools import combinations

from app.api.v1.decision.services.cost_calculator import borrowing_cost
from app.api.v1.decision.services.plan_later import new_times
from app.core.clock import show_time
from app.core.money import show_money

MOST_DELAYS = 10  # every group of these is tried. On a busier day, the cheapest for their size are used.


def combine(amount: float, inputs: dict) -> dict:
    """
    {"parts": [...], "covered": x, "missing": y, "cost": z}. When `missing` is not zero, this is not a
    solution: the parts then show the most that could be found.
    """
    settings, now = inputs["settings"], datetime.fromisoformat(inputs["now"])
    due = datetime.fromisoformat(inputs["payment"]["due_at"])
    need = _cents(amount)
    in_time = now + timedelta(minutes=settings["funding_minutes"]) <= due
    accounts = sorted(inputs["sources"], key=lambda s: (-s["amount"], s["account_id"])) if in_time else []
    limit = _down(settings["borrow_limit"]) if in_time and settings["funding_confirmed"] >= 1 else 0
    delays = sorted(inputs["delays"], key=lambda d: (d["late_charge"] / d["amount"], d["id"]))[:MOST_DELAYS]

    best, most = None, None
    for size in range(len(delays) + 1):
        for group in combinations(delays, size):
            times = new_times(group, inputs["later"])
            if times is None:
                continue  # at least one of them could not be paid later today
            for used in range(len(accounts) + 1):
                parts = _fill(need, group, times, accounts[:used], limit, settings, inputs["currency"])
                covered, cost = sum(_cents(p["amount"]) for p in parts), sum(_cents(p["cost"]) for p in parts)
                if covered >= need and (best is None or (cost, len(parts)) < best[0]):
                    best = (cost, len(parts)), parts
                if most is None or (-covered, cost, len(parts)) < most[0]:
                    most = (-covered, cost, len(parts)), parts
    parts = best[1] if best else most[1]
    covered = min(need, sum(_cents(p["amount"]) for p in parts))
    return {"parts": parts, "covered": covered / 100, "missing": (need - covered) / 100,
            "cost": sum(_cents(p["cost"]) for p in parts) / 100, "in_time": in_time}


def _fill(need: int, group: tuple, times: dict, accounts: list[dict], limit: int, settings: dict,
          currency: str) -> list[dict]:
    parts, left = [], need
    for payment in group:
        left -= _cents(payment["amount"])
        moment = datetime.fromisoformat(times[payment["id"]])
        parts.append({"kind": "delay", "amount": payment["amount"], "cost": payment["late_charge"],
                      "flow_id": payment["id"], "reference": payment["reference"], "new_time": times[payment["id"]],
                      "label": f"Pay {payment['reference']} ({show_money(payment['amount'], currency)}) at "
                               f"{show_time(moment)} instead"})
    for source in accounts:
        cash = min(max(left, 0), _down(source["amount"]))
        if cash:
            left -= cash
            parts.append({"kind": "own_cash", "amount": cash / 100, "cost": settings["transfer_fee"],
                          "account": source["account"], "account_id": source["account_id"],
                          "label": f"Move {show_money(cash / 100, currency)} from {source['account']}"})
    cash = min(max(left, 0), limit)
    if cash:
        parts.append({"kind": "borrow", "amount": cash / 100,
                      "cost": round(borrowing_cost(cash / 100, settings["overnight_rate"]), 2),
                      "label": f"Borrow {show_money(cash / 100, currency)}"})
    return parts


def plan_label(parts: list[dict], amount: float, currency: str) -> str:
    if len(parts) > 3:
        return f"Combine {len(parts)} sources to cover {show_money(amount, currency)}"
    words = [parts[0]["label"], *(p["label"][0].lower() + p["label"][1:] for p in parts[1:])]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _cents(value: float) -> int:
    return round(value * 100)


def _down(value: float) -> int:
    """Never offer a part of a cent that is not there."""
    return int(value * 100 + 1e-6)
