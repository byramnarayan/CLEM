"""Spec 1.2: the business value screen follows the real story of the day."""
import pytest

from app.api.v1.value.services.value_report import value_today


def _figures() -> dict:
    return value_today()["totals"][0]


def test_a_quiet_morning_has_no_figures(demo):
    assert value_today()["totals"] == [] and value_today()["cases"] == []


def test_the_main_story(demo):
    demo.go("13:30")
    assert _figures()["at_risk_now"]["amount"] == 3_000_000 and _figures()["cost_avoided"]["amount"] == 0
    demo.go("14:00")
    case = demo.case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    row = value_today()["cases"][0]
    assert row["shortfall"] == 3_000_000 and row["result"] == "not_known"
    demo.go("14:35")
    row = value_today()["cases"][0]
    assert row["result"] == "avoided" and row["cost_of_fix"] == pytest.approx(441.67)
    assert row["cost_avoided"] == pytest.approx(25391.66) and row["minutes_to_decide"] == 45
    assert _figures()["cost_avoided"] == {"amount": pytest.approx(25391.66), "cases": [case.id]}


def test_funding_that_was_not_needed(demo):
    demo.go("13:40")
    case = demo.case()
    demo.propose("treasurer", case, "borrow", "Better safe")
    demo.answer("checker", case)
    demo.play("receipt_lands").go("14:35")
    row = value_today()["cases"][0]
    assert row["result"] == "not_needed" and row["cost_avoided"] == 0 and row["cost_of_fix"] > 0


def test_a_missed_payment(demo):
    demo.go("15:00")
    assert value_today()["cases"][0]["result"] == "missed"
    assert _figures()["cost_of_misses"]["amount"] == pytest.approx(25833.33)


def test_a_held_payment_is_never_called_a_saving(demo):
    demo.go("13:05").play("wrong_amount")
    today = value_today()
    assert today["holds"][0]["actual"] == 900_000_000 and today["totals"] == []


def test_many_late_receipts_do_not_count_one_payment_twice(demo):
    demo.go("13:30").play("many_late")
    rows = [r for r in value_today()["cases"] if r["counted_with"] is None]
    counted = [r["id"] for r in rows]
    assert _figures()["at_risk_now"]["cases"] == counted
