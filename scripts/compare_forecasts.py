"""Compares Chronos with the simple forecast on made-up days that neither has seen.

Run it from the backend folder:  python ../scripts/compare_forecasts.py
Lower is better. The score is the pinball loss over the low, middle and high lines.
"""
import sys
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.estimates.flows import baseline  # noqa: E402
from app.estimates.flows.chronos import chronos  # noqa: E402
from app.simulator.bank_data import past_unscheduled  # noqa: E402

LINES = {"low": 0.1, "middle": 0.5, "high": 0.9}
CUTS = (0, 6, 12)  # how many half hours of the day are already known


def score(rows: list[dict], real: list[float]) -> float:
    return float(np.mean([max(q * (r - row[k]), (q - 1) * (r - row[k]))
                          for row, r in zip(rows, real, strict=True) for k, q in LINES.items()]))


chronos.load()
totals: dict[str, list[float]] = {"simple": [], "chronos": []}
for seed in range(6):
    days = [slots for _, slots in past_unscheduled(date(2026, 12, 23), np.random.default_rng(seed), 66)]
    for test in range(60, 66):
        for cut in CUTS:
            history, today = days[test - 60:test], days[test]
            totals["simple"].append(score(baseline.forecast(history, today[:cut], 20), today[cut:]))
            if chronos.ready:
                totals["chronos"].append(score(chronos.forecast(history, today[:cut], 20), today[cut:]))
for name, values in totals.items():
    print(f"{name:8s} average score {np.mean(values):9.1f} over {len(values)} forecasts" if values
          else f"{name:8s} not available: {chronos.problem}")
