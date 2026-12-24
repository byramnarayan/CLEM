"""Spec 1.2: what may, and may not, be called cost avoided."""
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

from app.api.v1.value.services.savings_calculator import CaseFacts, one_for_each_payment, totals, value_case

NINE = datetime(2026, 1, 5, 9)
HERO = CaseFacts(case_id=1, title="Late", currency="USD", payment_id=7, is_open=False, shortfall=Decimal(3_000_000),
                 cost_if_missed=Decimal("25833.33"), cost_of_fix=Decimal("441.67"), funded=True, opened_at=NINE,
                 decided_at=NINE + timedelta(minutes=45), shortfall_happened=True)


def test_a_real_shortfall_that_was_fixed():
    value = value_case(HERO)
    assert value.result == "avoided" and value.cost_avoided == Decimal("25391.66") and value.minutes_to_decide == 45


def test_money_that_came_in_time_saves_nothing():
    value = value_case(replace(HERO, shortfall_happened=False))
    assert value.result == "not_needed" and value.cost_avoided == 0


def test_a_missed_payment_is_not_a_saving():
    figures = totals([value_case(replace(HERO, payment_failed=True))])[0]
    assert figures["cost_avoided"]["amount"] == 0 and figures["cost_of_misses"]["amount"] == 25833.33


def test_an_unknown_result_is_left_out():
    figures = totals([value_case(replace(HERO, shortfall_happened=None, is_open=True))])[0]
    assert figures["cost_avoided"] == {"amount": 0.0, "cases": []} and figures["not_known"] == [1]


def test_one_payment_is_counted_once():
    rows = one_for_each_payment([HERO, replace(HERO, case_id=2, funded=False, decided_at=None)])
    assert [r.counted_with for r in rows] == [None, 1]
    assert totals(rows)[0]["cost_avoided"]["amount"] == 25391.66


def test_currencies_are_never_added_together():
    rows = one_for_each_payment([HERO, replace(HERO, case_id=2, payment_id=8, currency="INR")])
    assert [t["currency"] for t in totals(rows)] == ["INR", "USD"]
    assert all(t["cost_avoided"]["amount"] == 25391.66 for t in totals(rows))
