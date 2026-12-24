import pytest

from app.api.v1.estimates.services import forecast_baseline as baseline
from app.api.v1.estimates.services.arrival_chance import arrival_chance
from app.api.v1.estimates.services.arrival_stress import many_are_late
from app.api.v1.estimates.services.balance_projector import Receipt, project
from app.api.v1.simulator.services.bank_data import KESTREL_DELAYS


def test_worked_example():
    chance = arrival_chance(KESTREL_DELAYS, [], 30, 60)
    assert (chance.cases, 1 - chance.chance) == (20, pytest.approx(0.70))
    later = arrival_chance(KESTREL_DELAYS, [], 60, 30)
    assert (later.cases, round(1 - later.chance, 2)) == (17, 0.82)


def test_few_cases_use_similar_banks_and_none_means_no_arrival():
    assert arrival_chance([5, 90], KESTREL_DELAYS, 30, 60).based_on == "similar banks"
    nothing = arrival_chance([], [], 30, 60)
    assert (nothing.chance, nothing.low, nothing.high) == (0, 0, 1)


def test_exact_and_simulated_risk_agree():
    late = Receipt(1, "A", 6, True, 0.3, 0.17, 0.49)
    exact = project(-3, [late], [], 1)
    assert exact.exact and exact.shortfall == 3 and exact.chance == pytest.approx(0.7)
    drawn = project(-3, [late], [{"low": 0, "middle": 0, "high": 0.0001}], 1)
    assert not drawn.exact and drawn.chance == pytest.approx(0.7, abs=0.03)


def test_many_late_needs_enough_receipts():
    history = list(range(100))
    assert not many_are_late([(history, 99)] * 4)
    assert many_are_late([(history, 95)] * 6)
    assert not many_are_late([(history, 50)] * 6)


def test_simple_forecast_shape():
    days = [[float(slot) for slot in range(20)]] * 10
    rows = baseline.forecast(days, [0.0, 1.0], 20)
    assert len(rows) == 18 and rows[0]["middle"] == 2.0
