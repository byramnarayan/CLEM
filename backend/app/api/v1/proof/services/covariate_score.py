"""
File:    app/api/v1/proof/services/covariate_score.py
Feature: Proof (9)
Purpose: Goes through the real past days of one account, one by one. For each day it compares the simple forecast,
         Chronos as today, and Chronos with more knowledge about the day. No model sees a day before its turn.
"""
from datetime import date

import numpy as np

from app.api.v1.estimates.services import forecast_baseline as baseline
from app.api.v1.estimates.services.covariates import Knowledge, is_special
from app.api.v1.estimates.services.forecaster import SLOTS_PER_DAY
from app.api.v1.proof.services.forecast_test import CUTS, error_score, inside_range
from app.models import Calendar

MOST_NEEDED = {"days": 250, "special": 10, "better": 0.05, "inside_low": 0.75, "inside_high": 0.85}
FIRST_TEST = 60  # past days before the first test
SIMPLE, PLAIN, EXTRA = "simple", "plain", "extra"
AT_ONCE = 16  # days that Chronos reads together


def score(chronos, dates: list[date], days: list[list[float]], calendar: Calendar | None, knowledge: Knowledge) -> dict:
    """`chronos` needs `forecast_many`. The answer holds the figures, and what they still lack."""
    jobs = [(test, cut) for test in range(FIRST_TEST, len(days)) for cut in CUTS]
    special = {test: is_special(knowledge.marks(calendar, dates[test], dates[test]))
               for test in range(FIRST_TEST, len(days))}
    rows: dict[str, list[tuple[bool, float, float]]] = {SIMPLE: [], PLAIN: [], EXTRA: []}
    for start in range(0, len(jobs), AT_ONCE):
        part = jobs[start:start + AT_ONCE]
        known = [(days[:test], days[test][:cut]) for test, cut in part]
        marks = [[knowledge.marks(calendar, d, dates[test]) for d in dates[:test + 1]] for test, _ in part]
        found = {SIMPLE: [baseline.forecast(past, today, SLOTS_PER_DAY) for past, today in known],
                 PLAIN: chronos.forecast_many([(*k, None) for k in known], SLOTS_PER_DAY),
                 EXTRA: chronos.forecast_many([(*k, m) for k, m in zip(known, marks, strict=True)], SLOTS_PER_DAY)}
        for name, answers in found.items():
            for (test, cut), answer in zip(part, answers, strict=True):
                real = days[test][cut:]
                rows[name].append((special[test], error_score(answer, real), inside_range(answer, real)))
    return {"days": len(days), "tested": len(special), "special": sum(special.values()),
            "models": {name: _figures(found) for name, found in rows.items()}}


def _figures(rows: list[tuple[bool, float, float]]) -> dict:
    special = [loss for is_one, loss, _ in rows if is_one]
    return {"loss": round(float(np.mean([r[1] for r in rows])), 2) if rows else None,
            "special_loss": round(float(np.mean(special)), 2) if special else None,
            "inside": round(float(np.mean([r[2] for r in rows])), 3) if rows else None}


def lacks(result: dict) -> list[str]:
    """Every rule that is not met yet. Nothing here means that people may turn it on."""
    need, found = MOST_NEEDED, []
    if result["days"] < need["days"]:
        found.append(f"It needs {need['days']} real past days, and there are {result['days']}.")
    if result["special"] < need["special"]:
        found.append(f"It needs {need['special']} special days among the tested ones, and there are "
                     f"{result['special']}.")
    plain, extra = result["models"][PLAIN], result["models"][EXTRA]
    if extra["loss"] is None:
        return found
    if extra["loss"] > plain["loss"] * (1 - need["better"]):
        found.append(f"The error must be {need['better']:.0%} lower. It is {extra['loss']:,.0f}, and it was "
                     f"{plain['loss']:,.0f} without it.")
    if extra["special_loss"] is not None and extra["special_loss"] > plain["special_loss"]:
        found.append("The error is higher on special days.")
    if not need["inside_low"] <= extra["inside"] <= need["inside_high"]:
        found.append(f"{extra['inside']:.0%} of the real values are inside the range. It must be between 75% and 85%.")
    return found
