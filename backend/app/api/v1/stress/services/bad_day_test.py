"""
File:    app/api/v1/stress/services/bad_day_test.py
Feature: Stress the day (10)
Purpose: Plays the rest of the day with planned cash only. No chances and no AI: the same picture
         always gives the same result. Payments leave in time order. A payment without enough cash
         does not leave, so its cash stays for the next one.
Moved:   from app/stress/calculate/run_day.py. Only the imports changed.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.api.v1.stress.services.problems import NO_PROBLEM, Problems
from app.core.money import CENT

ZERO = Decimal(0)


@dataclass(frozen=True)
class Item:
    """One planned movement. `account_id` tells whose cash it changes."""

    id: int
    reference: str
    account_id: int
    is_payment: bool
    amount: Decimal
    comes_from: str | None  # the payment on our other account that must leave first
    unseen: bool  # its bank feed is down, so nobody can see it arrive


@dataclass(frozen=True)
class Plan:
    balances: dict[int, Decimal]
    items: tuple[Item, ...]  # in the order they happen. Money that is late is left out.


def make_plan(picture: dict, problems: Problems = NO_PROBLEM) -> Plan:
    left = 1 - problems.less_cash / 100
    dark = {a["id"] for a in picture["accounts"] if not a["feed_ok"] or a["feed"] in problems.feeds_down}
    balances = {}
    for account in picture["accounts"]:
        balance = Decimal(account["balance"])
        balances[account["id"]] = (balance * left).quantize(CENT) if balance > 0 else balance
    now = datetime.fromisoformat(picture["now"])
    items = []
    for flow in picture["flows"]:
        coming = flow["direction"] == "in"
        if coming and (flow["late"] or flow["reference"] in problems.late_receipts):
            continue
        moment = max(datetime.fromisoformat(flow["due_at"]), now)
        # At the same minute: our own cash leaves, then receipts arrive, then payments leave.
        turn = 1 if coming else 0 if flow["kind"] == "funding" else 2
        items.append(((moment, turn, flow["id"]), Item(
            flow["id"], flow["reference"], flow["account_id"], not coming, Decimal(flow["amount"]),
            flow["comes_from"], coming and flow["account_id"] in dark)))
    return Plan(balances, tuple(item for _, item in sorted(items, key=lambda pair: pair[0])))


def play(plan: Plan, see_everything: bool) -> dict[int, Decimal]:
    """How much each payment is short. Zero means it pays."""
    cash, short, failed = dict(plan.balances), {}, set()
    for item in plan.items:
        if not item.is_payment:
            arrives = (see_everything or not item.unseen) and item.comes_from not in failed
            cash[item.account_id] += item.amount if arrives else ZERO
            continue
        missing = max(item.amount - cash[item.account_id], ZERO)
        short[item.id] = missing
        if missing:
            failed.add(item.reference)
        else:
            cash[item.account_id] -= item.amount
    return short
