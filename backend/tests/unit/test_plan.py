"""The combined plan, checked against trying every possible mix."""
from datetime import UTC, datetime, timedelta
from itertools import product
from random import Random

import pytest

from app.api.v1.decision.services.cost_calculator import borrowing_cost
from app.api.v1.decision.services.funding_plan import combine, plan_label
from app.api.v1.decision.services.plan_later import new_times

NOW = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
DUE = NOW + timedelta(minutes=60)


def facts(sources=(), delays=(), later=(), limit=0, fee=120, rate=5.3, minutes=10, confirmed=1):
    return {
        "now": NOW.isoformat(), "currency": "USD", "payment": {"due_at": DUE.isoformat()},
        "settings": {"funding_minutes": minutes, "borrow_limit": limit, "funding_confirmed": confirmed,
                     "transfer_fee": fee, "overnight_rate": rate},
        "sources": [{"account": f"A{i}", "account_id": i, "amount": a} for i, a in enumerate(sources, 1)],
        "delays": [{"id": i, "reference": f"D{i}", "amount": a, "late_charge": c}
                   for i, (a, c) in enumerate(delays, 1)],
        "later": [{"at": (DUE + timedelta(minutes=5 * i)).isoformat(), "amount": a} for i, a in enumerate(later, 1)]}


def kinds(plan):
    return [(p["kind"], p["amount"]) for p in plan["parts"]]


def test_the_example_in_the_spec():
    plan = combine(3e6, facts(sources=[0.7e6, 1.1e6], limit=2e6))
    # Moving the $0.7M too would cost $120 more and save only $103 of interest.
    assert kinds(plan) == [("own_cash", 1.1e6), ("borrow", 1.9e6)]
    assert plan["cost"] == pytest.approx(120 + borrowing_cost(1.9e6, 5.3), abs=0.01)


def test_not_enough_shows_what_is_missing():
    plan = combine(3e6, facts(sources=[0.4e6], limit=2e6))
    assert (plan["covered"], plan["missing"]) == (2.4e6, 0.6e6)


def test_cash_that_comes_too_late_is_not_counted():
    plan = combine(100, facts(sources=[500], limit=500, minutes=61))
    assert plan["parts"] == [] and plan["missing"] == 100 and plan["in_time"] is False


def test_borrowing_that_is_not_confirmed_is_not_used():
    assert kinds(combine(100, facts(sources=[60, 50], limit=500, confirmed=0))) == [("own_cash", 60), ("own_cash", 40)]


def test_equal_cost_takes_fewer_parts():
    plan = combine(100, facts(sources=[60, 40], delays=[(100, 0)], later=[100], fee=0))
    assert kinds(plan) == [("delay", 100)]


def test_a_payment_is_not_delayed_when_it_cannot_be_paid_later():
    assert combine(100, facts(delays=[(100, 1)], later=[99]))["missing"] == 100
    assert combine(100, facts(delays=[(100, 1)], later=[150, -60]))["missing"] == 100  # a later payment needs it
    assert combine(100, facts(delays=[(100, 1)], later=[150, -50]))["missing"] == 0


def test_two_delayed_payments_do_not_use_the_same_cash():
    group = [{"id": 1, "amount": 60}, {"id": 2, "amount": 50}]
    assert new_times(group, [{"at": "a", "amount": 100}]) is None
    assert new_times(group, [{"at": "a", "amount": 100}, {"at": "b", "amount": 10}]) == {2: "a", 1: "b"}


def test_labels_read_like_a_sentence():
    plan = combine(3e6, facts(sources=[1.1e6], limit=2e6))
    assert plan_label(plan["parts"], 3e6, "USD") == "Move $1.1M from A1 and borrow $1.9M"
    assert plan_label([{"label": "x"}] * 4, 3e6, "USD") == "Combine 4 sources to cover $3M"


def every_mix(need, f):
    """Slow and simple: every whole number from every source, and every group of delays."""
    best = None
    accounts = [s["amount"] for s in f["sources"]]
    for take in product((0, 1), repeat=len(f["delays"])):
        group = [d for d, yes in zip(f["delays"], take, strict=True) if yes]
        total_later = sum(m["amount"] for m in f["later"])
        if group and sum(d["amount"] for d in group) > total_later:
            continue
        for moved in product(*(range(a + 1) for a in accounts)):
            borrowed = max(0, need - sum(moved) - sum(d["amount"] for d in group))
            if borrowed > f["settings"]["borrow_limit"]:
                continue
            cost = sum(d["late_charge"] for d in group) + sum(f["settings"]["transfer_fee"] for m in moved if m)
            cost += round(borrowing_cost(borrowed, f["settings"]["overnight_rate"]), 2)
            key = (round(cost * 100), len(group) + sum(m > 0 for m in moved) + (borrowed > 0))
            best = key if best is None else min(best, key)
    return best


def test_same_answer_as_every_possible_mix():
    random, solved = Random(7), 0
    for _ in range(600):
        f = facts(sources=[random.randint(1, 7) for _ in range(random.randint(0, 3))],
                  delays=[(random.randint(1, 6), random.randint(0, 9)) for _ in range(random.randint(0, 3))],
                  later=[random.randint(1, 9) for _ in range(random.randint(0, 2))],
                  limit=random.randint(0, 8), fee=random.randint(0, 5), rate=36_000 * random.choice((0.1, 0.5, 1)))
        need = random.randint(1, 18)
        plan, best = combine(need, f), every_mix(need, f)
        assert (plan["missing"] == 0) == (best is not None), (need, f)
        if best:
            solved += 1
            assert (round(plan["cost"] * 100), len(plan["parts"])) == best, (need, f, plan)
    assert solved > 200
