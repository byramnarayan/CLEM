"""Phase 5: the sums of the account planner, checked against small cases that were worked out by hand."""
import pytest

from app.api.v1.decision.services.planner.account_plan import make_plan, rank
from app.api.v1.decision.services.planner.joint_risk import joint_view, smallest_groups
from app.api.v1.estimates.services.arrival_chance import arrival_chance
from app.api.v1.estimates.services.balance_projector import Receipt
from app.core.settings_store import CATALOGUE

M = 1_000_000
DAY = "2026-12-24T"
SETTINGS = {key: float(s.default) for key, s in CATALOGUE.items()}


def late(number, amount, miss=0.238, name=None):
    return Receipt(number, name or f"R{number}", amount, True, 1 - miss, 1 - miss, 1 - miss)


def names(groups):
    return [sorted(r.label for r in g) for g in groups]


def payment(number, amount, at, hard=True, charge=None):
    return {"id": number, "reference": f"P{number}", "party": "X", "amount": amount, "due_at": f"{DAY}{at}:00+05:30",
            "hard_deadline": hard, "late_charge": charge}


def facts(usable, payments, receipts=(), now="13:15", sources=(), borrow=25 * M, settings=None, cutoffs=None, delays=(),
          later=()):
    """`certain` is what is left after each payment and all payments before it."""
    rows, left = [], usable
    for p in payments:
        left -= p["amount"]
        rows.append({
            "kind": "funding", "now": f"{DAY}{now}:00+05:30", "account": "A", "currency": "USD", "balance": usable,
            "certain": left, "committed": 0.0, "not_confirmed": 0.0, "too_late": 0.0, "payment": p,
            "receipts": [{"id": r.id, "label": r.label, "amount": r.amount, "late": r.late, "chance": r.chance,
                          "low": r.low, "high": r.high} for r in receipts],
            "arrival_facts": [], "unscheduled": [], "forecast_model": "none", "feed_ok": True,
            "feed_silent_at": f"{DAY}18:00:00+05:30", "many_late": False, "sources": list(sources),
            "spare_cash": sources[0] if sources else {"account": None, "account_id": None, "amount": 0.0},
            "delays": list(delays), "later": list(later), "settings": {**SETTINGS, **(settings or {})},
            "careful": True})
    cut = {"borrow": "18:00", "own_cash": "18:00", **(cutoffs or {})}
    return {"account_id": 1, "account": "A", "currency": "USD", "now": f"{DAY}{now}:00+05:30", "payments": rows,
            "borrow_left": borrow, "cutoffs": {k: f"{DAY}{v}:00+05:30" for k, v in cut.items()},
            "reserved": {"borrow": 0.0, "accounts": {}}}


def results(*args, **more):
    return [r["result"] for r in make_plan(facts(*args, **more))["payments"]]


# --- the careful limit ---

@pytest.mark.parametrize(("cases", "limit"), [(10, 0.238), (60, 0.048)])
def test_35_the_careful_limit_with_no_misses(cases, limit):
    chance = arrival_chance([5] * cases, [], 0, 60)
    assert round(1 - chance.low, 3) == limit
    assert 1 - chance.low == pytest.approx(1 - 0.05 ** (1 / (cases + 1)))


def test_89_no_history_means_the_money_will_not_come():
    assert 1 - arrival_chance([], [], 0, 60).low == 1


# --- which receipts break a payment ---

def test_two_receipts_that_only_break_it_together():
    a, b = late(1, 3 * M, 0.238), late(2, 4 * M, 0.048)
    view = joint_view(-2 * M, [a, b], 0)
    assert (view.shortfall, view.groups, round(view.high, 3)) == (2 * M, [["R1", "R2"]], 0.048)


def test_each_receipt_alone_breaks_it_so_the_chances_add_up():
    view = joint_view(-6 * M, [late(1, 3 * M, 0.238), late(2, 4 * M, 0.048)], 0)  # $12M and $7M late, $18M to pay
    assert (names(smallest_groups(-6 * M, [late(1, 3 * M), late(2, 4 * M)])), round(view.high, 3)) == (
        [["R2"], ["R1"]], 0.286)


def test_the_sum_stops_at_one_hundred_per_cent():
    assert joint_view(-3 * M, [late(n, M, 0.9) for n in range(3)], 0).high == 1


def test_short_even_when_all_late_money_comes():
    assert joint_view(-9 * M, [late(1, 3 * M)], 0).high == 1


def test_a_late_receipt_that_nobody_needs_has_no_group():
    view = joint_view(2 * M, [late(1, 9 * M)], 0)
    assert (view.shortfall, view.groups, view.high) == (0, [], 0)


def test_only_the_smallest_groups_count():
    receipts = [late(1, 5 * M), late(2, 2 * M), late(3, 2 * M)]
    assert names(smallest_groups(-5 * M, receipts)) == [["R1"]]  # spare $4M: 2 + 2 is exactly enough, 5 is too much


def test_above_ten_receipts_the_extra_ones_are_missing():
    receipts = [late(n, M, 0.05) for n in range(1, 11)] + [late(11, M / 2, 0.05)]
    assert names(smallest_groups(-10 * M, receipts)) == [[f"R{n}"] for n in sorted(range(1, 11), key=lambda n: n)]
    assert smallest_groups(-10.4 * M, receipts) == [()]  # it would only be enough with the eleventh


# --- the gaps of one account ---

def test_32_and_33_two_late_receipts_one_gap():
    pay = [payment(1, 14 * M, "14:00")]
    both = results(12 * M, pay, [late(1, 3 * M), late(2, 4 * M)])[0]
    assert (both["shortfall"], both["groups"]) == (2 * M, [["R1", "R2"]])
    assert results(16 * M, pay, [late(1, 3 * M)])[0]["advice"] == "no_action"


def test_34_the_first_gap_is_covered_before_the_next_is_worked_out():
    found = results(12 * M, [payment(1, 14 * M, "14:00"), payment(2, 3 * M, "15:00")], [late(1, 5 * M)])
    assert [r["shortfall"] for r in found] == [2 * M, 3 * M]


def test_the_same_money_is_never_used_twice():
    source = [{"account": "B", "account_id": 2, "amount": 4.0 * M}]
    found = results(12 * M, [payment(1, 14 * M, "14:00"), payment(2, 3 * M, "15:00")], [late(1, 5 * M)],
                    sources=source, borrow=2.5 * M)
    assert [r["options"][0]["id"] for r in found] == ["own_cash", "plan"]  # $2M of B is left, so the second is a mix
    assert {p["kind"]: p["amount"] for p in found[1]["options"][0]["parts"]} == {"own_cash": 2 * M, "borrow": 1 * M}


# --- sources and their times ---

def option(result, name):
    return next(o for o in result["options"] if o["id"] == name)


def test_36_borrowing_is_not_offered_after_its_cut_off():
    found = results(12 * M, [payment(1, 14 * M, "14:00")], [late(1, 3 * M)], cutoffs={"borrow": "13:00"})[0]
    assert not option(found, "borrow")["available"] and "13:00" in option(found, "borrow")["why_not"]
    assert found["advice"] == "no_advice" and found["missing"] == 2 * M


def test_a_cut_off_makes_the_decision_earlier():
    found = results(12 * M, [payment(1, 14 * M, "14:30")], [late(1, 3 * M)], cutoffs={"borrow": "13:40"})[0]
    assert found["decide_by"] == f"{DAY}13:30:00+05:30"


def test_the_usual_times_still_add_up_to_thirty_minutes():
    assert results(12 * M, [payment(1, 14 * M, "14:00")], [late(1, 3 * M)])[0]["decide_by"] == f"{DAY}13:30:00+05:30"


def test_each_source_has_its_own_time():
    source = [{"account": "B", "account_id": 2, "amount": 4.0 * M}]
    found = results(12 * M, [payment(1, 14 * M, "14:00")], [late(1, 3 * M)], sources=source,
                    settings={"move_minutes": 25})[0]
    assert option(found, "own_cash")["decide_by"][11:16] == "13:15" and option(found, "borrow")["decide_by"][11:16] \
        == "13:30"
    assert found["option"] == "own_cash" and found["advice"] == "act"  # the cheapest one is due now


def test_money_that_would_come_too_late_is_not_offered():
    found = results(12 * M, [payment(1, 14 * M, "14:00")], [late(1, 3 * M)], now="13:55")[0]
    assert "after the deadline" in option(found, "borrow")["why_not"] and found["advice"] == "no_advice"


def test_one_payment_that_can_wait_is_a_source_of_its_own():
    delay = {"id": 9, "reference": "SUP", "party": "X", "amount": 3.0 * M, "late_charge": 50.0,
             "due_at": f"{DAY}13:50:00+05:30"}
    later = [{"at": f"{DAY}15:00:00+05:30", "amount": 5.0 * M}]
    found = results(12 * M, [payment(1, 14 * M, "14:00")], [late(1, 3 * M)], delays=[delay], later=later)[0]
    best = found["options"][0]
    assert (best["id"], best["cost_if_needed"], best["parts"][0]["kind"]) == ("plan", 50, "delay")


def test_the_limit_for_fixed_deadlines_is_off_and_can_be_turned_on():
    pay, small = [payment(1, 14 * M, "14:00")], [late(1, 7 * M, 0.001)]
    assert results(12 * M, pay, small)[0]["advice"] == "accept_risk"
    assert results(12 * M, pay, small, settings={"clearing_failure_limit": 0.05})[0]["advice"] == "wait"


def test_due_now_comes_first_and_then_the_larger_loss():
    plan = make_plan(facts(12 * M, [payment(1, 14 * M, "13:40"), payment(2, 3 * M, "15:00")], [late(1, 5 * M)]))
    assert sorted(plan["payments"], key=rank)[0]["inputs"]["payment"]["id"] == 1
