"""
File:    app/api/v1/stress/services/weakest_point_finder.py
Feature: Stress the day (10)
Purpose: Works backwards: what is the smallest problem that breaks each payment? Three answers for
         each payment: one late receipt, cash that leaves the account, or a pair of the two.
Moved:   from app/stress/calculate/smallest.py. Only the imports changed.
"""
from decimal import Decimal
from itertools import combinations

from app.api.v1.stress.services.bad_day_test import ZERO, Plan, make_plan, play
from app.api.v1.stress.services.problems import Problems

MOST_PAIR_RECEIPTS = 30  # keeps the search fast on a busy day. The largest receipts are tried.


def cash_room(plan: Plan, payment_id: int) -> Decimal | None:
    """
    The payment still pays when exactly this much leaves its account now, and fails at one cent more.

    A larger loss can stop an earlier payment, and then that cash stays for this one. So each range of
    losses is followed by itself: inside a range, cash is always `start - loss`.
    """
    target = next(i for i in plan.items if i.id == payment_id)
    today = play(plan, see_everything=False)
    failed = {i.reference for i in plan.items if i.is_payment and today[i.id]}
    ranges: list[tuple[Decimal, Decimal | None, Decimal]] = [(ZERO, None, plan.balances[target.account_id])]
    for item in plan.items:
        if item.account_id != target.account_id:
            continue
        if not item.is_payment:
            if not item.unseen and item.comes_from not in failed:
                ranges = [(low, high, start + item.amount) for low, high, start in ranges]
            continue
        after, breaks = [], []
        for low, high, start in ranges:
            limit = start - item.amount  # pays while loss <= limit
            if limit > low or (limit == low == ZERO):
                paid_until = limit if high is None else min(limit, high)
                after.append((low, paid_until, start - item.amount))
            if high is None or limit < high:
                breaks.append((max(limit, low), high, start))
        if item.id == payment_id:
            return min((low for low, _, _ in breaks), default=None)
        ranges = after + breaks
    return None


def smallest_problems(picture: dict) -> list[dict]:
    """Every payment that would pay today, starting with the one that has the least room."""
    plan = make_plan(picture)
    today, seen = play(plan, see_everything=False), play(plan, see_everything=True)
    accounts = {a["id"]: a for a in picture["accounts"]}
    receipts = [f for f in picture["flows"] if f["direction"] == "in" and not f["late"]]
    receipts.sort(key=lambda f: (Decimal(f["amount"]), f["reference"]))
    fails_without = {f["reference"]: _fails(picture, f["reference"]) for f in receipts}
    pairs = {}
    for first, second in combinations(receipts[-MOST_PAIR_RECEIPTS:], 2):
        names = (first["reference"], second["reference"])
        pairs[names] = _fails(picture, *names)

    rows = []
    for flow in (f for f in picture["flows"] if f["direction"] == "out"):
        account = accounts[flow["account_id"]]
        row = {"id": flow["id"], "reference": flow["reference"], "party": flow["party"],
               "amount": float(flow["amount"]), "due_at": flow["due_at"], "account": account["name"],
               "currency": account["currency"], "fixed": flow["fixed"], "already": bool(today[flow["id"]]),
               "unsure": bool(today[flow["id"]]) and not seen[flow["id"]],  # only a silent feed hides the answer
               "short": float(today[flow["id"]]), "room": None, "receipts": [], "pair": None, "realistic": True}
        if not row["already"]:
            room = cash_room(plan, flow["id"])
            row["room"] = float(room)
            row["receipts"] = [_receipt(f) for f in receipts if flow["id"] in fails_without[f["reference"]]]
            half = Decimal(account["balance"]) * Decimal(picture["realistic_share"]) / 100
            row["realistic"] = bool(row["receipts"]) or room <= half
            if not row["receipts"]:
                row["pair"] = _smallest_pair(picture, flow["id"], receipts, pairs, room)
        rows.append(row)
    return sorted(rows, key=lambda r: (not r["already"], r["room"] or 0, r["due_at"], r["id"]))


def _fails(picture: dict, *late: str) -> set[int]:
    short = play(make_plan(picture, Problems(late_receipts=late)), see_everything=False)
    return {payment for payment, missing in short.items() if missing}


def _receipt(flow: dict) -> dict:
    return {"reference": flow["reference"], "party": flow["party"], "amount": float(flow["amount"])}


def _smallest_pair(picture: dict, payment: int, receipts: list[dict], pairs: dict, room: Decimal) -> dict | None:
    """Two late receipts if that is enough. Otherwise one late receipt, and the cash loss that is then enough."""
    by_name = {f["reference"]: f for f in receipts}
    two = [names for names, failed in pairs.items() if payment in failed]
    if two:
        best = min(two, key=lambda names: (sum(Decimal(by_name[n]["amount"]) for n in names), names))
        return {"receipts": [_receipt(by_name[n]) for n in best], "cash": None}
    found = []
    for flow in receipts:
        left = cash_room(make_plan(picture, Problems(late_receipts=(flow["reference"],))), payment)
        if left is not None and left < room:
            found.append((left, flow["reference"]))
    if not found:
        return None
    left, name = min(found)
    return {"receipts": [_receipt(by_name[name])], "cash": float(left)}
