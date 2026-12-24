"""
File:    app/api/v1/value/services/savings_calculator.py
Feature: Value (8)
Purpose: The sums behind the business value screen. No database here, so every rule is easy to test.
Moved:   from app/value/calculate.py. Only the imports changed.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

ZERO = Decimal(0)

# What each result means for the money. Only "avoided" adds to cost avoided.
AVOIDED, NOT_NEEDED, MISSED = "avoided", "not_needed", "missed"
NO_COST, NOT_KNOWN = "no_cost", "not_known"


@dataclass(frozen=True)
class CaseFacts:
    """One case about a payment that could be short of cash."""

    case_id: int
    title: str
    currency: str
    payment_id: int | None
    is_open: bool
    shortfall: Decimal
    cost_if_missed: Decimal
    cost_of_fix: Decimal  # zero when nothing was approved, or people chose to wait
    funded: bool
    opened_at: datetime
    decided_at: datetime | None
    shortfall_happened: bool | None  # None until the bank confirms the result
    payment_failed: bool = False


@dataclass(frozen=True)
class CaseValue:
    facts: CaseFacts
    result: str
    cost_avoided: Decimal
    minutes_to_decide: int | None
    counted_with: int | None = None  # another case about the same payment holds the figures


def value_case(facts: CaseFacts) -> CaseValue:
    if facts.shortfall_happened is None:
        result = NOT_KNOWN
    elif facts.payment_failed:
        result = MISSED
    elif facts.shortfall_happened and facts.funded:
        result = AVOIDED
    else:
        result = NOT_NEEDED if facts.funded else NO_COST
    avoided = facts.cost_if_missed - facts.cost_of_fix if result == AVOIDED else ZERO
    waited = round((facts.decided_at - facts.opened_at).total_seconds() / 60) if facts.decided_at else None
    return CaseValue(facts, result, avoided, waited)


def one_for_each_payment(rows: list[CaseFacts]) -> list[CaseValue]:
    """Two late receipts can threaten the same payment. Its money must be counted only once."""
    groups: dict[int, list[CaseFacts]] = defaultdict(list)
    for row in rows:
        groups[row.payment_id if row.payment_id is not None else -row.case_id].append(row)
    values = []
    for group in groups.values():
        main = max(group, key=lambda r: (r.funded, r.decided_at is not None, r.shortfall, -r.case_id))
        for row in group:
            value = value_case(row)
            if row is not main:
                value = CaseValue(row, value.result, ZERO, value.minutes_to_decide, counted_with=main.case_id)
            values.append(value)
    return sorted(values, key=lambda v: v.facts.case_id)


def totals(values: list[CaseValue]) -> list[dict]:
    """One set of figures for each currency. Different currencies are never added together."""
    by_currency: dict[str, list[CaseValue]] = defaultdict(list)
    for value in values:
        if value.counted_with is None:
            by_currency[value.facts.currency].append(value)
    return [_figures(currency, rows) for currency, rows in sorted(by_currency.items())]


def _figures(currency: str, rows: list[CaseValue]) -> dict:
    def figure(pick, amount) -> dict:
        chosen = [r for r in rows if pick(r)]
        return {"amount": float(sum((amount(r) for r in chosen), ZERO)), "cases": [r.facts.case_id for r in chosen]}

    waits = [r for r in rows if r.minutes_to_decide is not None]
    known = [r for r in rows if r.result != NOT_KNOWN]
    return {
        "currency": currency,
        "at_risk_now": figure(lambda r: r.facts.is_open and r.result == NOT_KNOWN and not r.facts.funded,
                              lambda r: r.facts.shortfall),
        "protected": figure(lambda r: r.result == AVOIDED, lambda r: r.facts.shortfall),
        "fix_cost": figure(lambda r: r.facts.funded, lambda r: r.facts.cost_of_fix),
        "cost_avoided": figure(lambda r: r.result == AVOIDED, lambda r: r.cost_avoided),
        "cost_of_misses": figure(lambda r: r.result == MISSED, lambda r: r.facts.cost_if_missed),
        "minutes_to_decide": {
            "average": round(sum(r.minutes_to_decide for r in waits) / len(waits)) if waits else None,
            "cases": [r.facts.case_id for r in waits]},
        "not_known": [r.facts.case_id for r in rows if r not in known],
    }
