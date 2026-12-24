"""The stress rules on small, made-up days. No database is needed."""
from decimal import Decimal
from random import Random

import pytest

from app.api.v1.stress.services.bad_day_test import make_plan, play
from app.api.v1.stress.services.problems import NO_PROBLEM, Problems, read_problems
from app.api.v1.stress.services.result import test_day as run_test
from app.api.v1.stress.services.weakest_point_finder import smallest_problems
from app.core.errors import ClemError


def day(balance, *flows, feed_ok=True, share="50"):
    """Each flow is (name, amount, hour). A minus amount is a payment. Hours before 12 are already late."""
    return {
        "now": "2026-01-05T12:00:00+00:00", "realistic_share": share,
        "accounts": [{"id": 1, "name": "Nostro", "currency": "USD", "balance": str(balance), "feed": "M",
                      "feed_name": "Meridian", "feed_ok": feed_ok}],
        "flows": [{"id": i, "reference": name, "account_id": 1, "direction": "in" if amount > 0 else "out",
                   "party": name, "kind": "x", "amount": str(abs(amount)), "fixed": False, "comes_from": None,
                   "due_at": f"2026-01-05T{hour:02d}:00:00+00:00", "late": amount > 0 and hour < 12}
                  for i, (name, amount, hour) in enumerate(flows, start=1)]}


def answers(picture, **problems):
    chosen = read_problems(problems.get("late", []), problems.get("less", 0), problems.get("dark", []))
    result = run_test(picture, chosen)
    return {p["reference"]: (p["answer"], p["short"], p["already"]) for p in result["payments"]}


def test_a_failed_payment_leaves_its_cash_for_the_next_one():
    assert answers(day(5, ("BIG", -8, 13), ("SMALL", -4, 14))) == {
        "BIG": ("fails", 3, True), "SMALL": ("pays", 0, False)}


def test_a_receipt_at_the_same_minute_counts():
    assert answers(day(0, ("PAY", -5, 13), ("IN", 5, 13)))["PAY"][0] == "pays"


def test_money_that_is_already_late_is_not_counted():
    picture = day(1, ("OLD", 9, 11), ("PAY", -5, 13))
    assert answers(picture)["PAY"] == ("fails", 4, True)
    assert "OLD is already late" in run_test(picture, NO_PROBLEM)["notes"][0]


def test_a_silent_feed_gives_cannot_confirm_only_when_it_matters():
    picture = day(5, ("IN", 6, 13), ("A", -8, 14), ("B", -1, 15), ("C", -20, 16))
    found = answers(picture, dark=["M"])
    assert found["A"] == ("cannot_confirm", 3, False)
    assert found["B"][0] == "pays"
    assert found["C"][0] == "fails"  # it fails even if every receipt comes


def test_nothing_fails_and_nothing_left():
    assert run_test(day(9, ("PAY", -5, 13)), NO_PROBLEM)["headline"] == "Every payment still has enough cash."
    assert run_test(day(9, ("IN", 5, 13)), NO_PROBLEM)["headline"].startswith("No payments are left")


@pytest.mark.parametrize("share", [-1, 100.01, "nan", "text", float("inf")])
def test_bad_percentages_are_refused(share):
    with pytest.raises(ClemError, match="between 0 and 100"):
        read_problems([], share, [])


def test_all_cash_gone_is_allowed_and_a_minus_balance_stays():
    assert make_plan(day(5), Problems(less_cash=Decimal(100))).balances == {1: 0}
    assert make_plan(day(-5), Problems(less_cash=Decimal(100))).balances == {1: -5}


def test_own_transfer_only_arrives_when_it_leaves_the_other_account():
    picture = day(2, ("FUND", 3, 13), ("PAY", -5, 14))
    picture["accounts"].append({**picture["accounts"][0], "id": 2, "name": "Custody", "balance": "3"})
    picture["flows"].append({**picture["flows"][1], "id": 9, "reference": "FUND-OUT", "account_id": 2,
                             "kind": "funding", "amount": "3", "due_at": picture["flows"][0]["due_at"]})
    picture["flows"][0] |= {"kind": "funding", "comes_from": "FUND-OUT"}
    assert answers(picture)["PAY"][0] == "pays"
    assert answers(picture, less=1)["PAY"][0] == "fails"


def test_exact_limit_pays_and_one_cent_more_fails():
    row = smallest_problems(day(5, ("IN", 6, 13), ("PAY", -8, 14)))[0]
    assert row["room"] == 3 and [r["reference"] for r in row["receipts"]] == ["IN"]
    for lost, answer in ((3, "pays"), (Decimal("3.01"), "fails")):
        assert answers(day(5 - lost, ("IN", 6, 13), ("PAY", -8, 14)))["PAY"][0] == answer


def test_all_receipts_that_are_enough_are_named_smallest_first():
    row = smallest_problems(day(1, ("BIG", 9, 13), ("MID", 4, 13), ("TINY", 1, 13), ("PAY", -13, 14)))[0]
    assert [r["reference"] for r in row["receipts"]] == ["MID", "BIG"] and row["pair"] is None


def test_no_realistic_problem_still_shows_the_amount():
    picture = day(10, ("PAY", -2, 14))
    assert (smallest_problems(picture)[0]["realistic"], smallest_problems(picture)[0]["room"]) == (False, 8)
    assert smallest_problems({**picture, "realistic_share": "80"})[0]["realistic"] is True


def test_smallest_pair():
    two = smallest_problems(day(5, ("A", 3, 13), ("B", 4, 13), ("C", 5, 13), ("PAY", -10, 14)))[0]
    assert two["receipts"] == [] and [r["reference"] for r in two["pair"]["receipts"]] == ["A", "C"]
    mixed = smallest_problems(day(5, ("A", 3, 13), ("PAY", -4, 14)))[0]
    assert mixed["pair"] == {"receipts": [{"reference": "A", "party": "A", "amount": 3}], "cash": 1}


def test_cash_room_is_right_on_random_days():
    """Compare with trying every loss, one unit at a time."""
    random = Random(3)
    for _ in range(400):
        flows = [(f"F{i}", random.choice((-1, -1, 1)) * random.randint(1, 9), random.randint(12, 18)) for i in range(6)]
        cash = random.randint(0, 15)
        for row in smallest_problems(day(cash, *flows)):
            def fails(lost, wanted=row["id"], cash=cash, flows=flows):
                return play(make_plan(day(cash - lost, *flows)), False)[wanted] > 0
            if row["already"]:
                assert fails(0)
                continue
            # whole units fail from the unit after the limit, and the limit itself always pays
            tried = next(lost for lost in range(200) if fails(lost))
            assert fails(Decimal(str(row["room"])) + Decimal("0.01"))
            assert not fails(Decimal(str(row["room"]))) and row["room"] <= tried <= row["room"] + 1, (cash, flows, row)
