"""
File:    app/api/v1/proof/services/forecast_test.py
Feature: Proof (9)
Purpose: Runs both forecasts on made-up days that neither has seen, and scores them the same way.
Moved:   from app/proof/forecast/compare.py. Only the imports changed.
"""
from collections.abc import Callable
from datetime import date

import numpy as np

from app.api.v1.estimates.services import forecast_baseline as baseline
from app.api.v1.estimates.services.forecaster import SLOTS_PER_DAY
from app.api.v1.simulator.services.bank_data import past_unscheduled

LINES = {"low": 0.1, "middle": 0.5, "high": 0.9}
CUTS = {0: "Start of the day", 6: "11:00", 12: "14:00"}  # how many half hours are already known
HISTORY, TEST_DAYS, BANKS = 60, 6, 6
Forecast = Callable[[list[list[float]], list[float], int], list[dict]]


def error_score(rows: list[dict], real: list[float]) -> float:
    """Pinball loss over the low, middle and high lines. Lower is better."""
    return float(np.mean([max(q * (r - row[k]), (q - 1) * (r - row[k]))
                          for row, r in zip(rows, real, strict=True) for k, q in LINES.items()]))


def inside_range(rows: list[dict], real: list[float]) -> float:
    """Share of real values between the low and the high line. A perfect range gives 80%."""
    return float(np.mean([row["low"] <= r <= row["high"] for row, r in zip(rows, real, strict=True)]))


def compare(forecasts: dict[str, Forecast]) -> dict:
    """`forecasts` holds the simple forecast, and Chronos when it is installed."""
    scores: dict[str, dict[int, list[float]]] = {name: {cut: [] for cut in CUTS} for name in forecasts}
    inside: dict[str, list[float]] = {name: [] for name in forecasts}
    for bank in range(BANKS):
        random = np.random.default_rng(bank)
        days = [slots for _, slots in past_unscheduled(date(2026, 12, 23), random, HISTORY + TEST_DAYS)]
        for test in range(HISTORY, HISTORY + TEST_DAYS):
            for cut in CUTS:
                known, real = days[test][:cut], days[test][cut:]
                for name, forecast in forecasts.items():
                    rows = forecast(days[test - HISTORY:test], known, SLOTS_PER_DAY)
                    scores[name][cut].append(error_score(rows, real))
                    inside[name].append(inside_range(rows, real))
    return {
        "examples": BANKS * TEST_DAYS * len(CUTS),
        "models": [{
            "name": name,
            "score": round(float(np.mean([s for rows in scores[name].values() for s in rows]))),
            "by_time": [{"known_until": CUTS[cut], "score": round(float(np.mean(rows)))}
                        for cut, rows in scores[name].items()],
            "inside_range": round(float(np.mean(inside[name])), 3),
        } for name in forecasts],
    }


def simple() -> dict[str, Forecast]:
    return {baseline.NAME: baseline.forecast}
