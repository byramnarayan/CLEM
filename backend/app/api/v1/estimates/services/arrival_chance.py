"""
File:    app/api/v1/estimates/services/arrival_chance.py
Feature: Predict cash (3)
Purpose: Will a late receipt arrive in time? Counts what happened in similar past cases.
Moved:   from app/estimates/arrival/estimator.py. Only the imports changed.
"""
from dataclasses import asdict, dataclass

from scipy.stats import beta

FEW_CASES = 10


@dataclass(frozen=True)
class ArrivalChance:
    chance: float
    low: float
    high: float
    cases: int
    arrived: int
    based_on: str  # own history, similar banks, no history

    def as_dict(self) -> dict:
        return asdict(self)


def arrival_chance(own: list[int], group: list[int], waited: float, left: float) -> ArrivalChance:
    """
    own, group: past delays in minutes, for this bank and for similar banks.
    waited: minutes since the money was due (negative if it is not due yet).
    left: minutes until the payment deadline.
    """
    for history, name in ((own, "own history"), (group, "similar banks")):
        still_missing = [delay for delay in history if delay > waited]
        if len(still_missing) >= FEW_CASES:
            return _count(still_missing, waited + left, name)
    return ArrivalChance(0.0, 0.0, 1.0, 0, 0, "no history")


def _count(still_missing: list[int], deadline_delay: float, name: str) -> ArrivalChance:
    cases = len(still_missing)
    arrived = sum(delay <= deadline_delay for delay in still_missing)
    # A 90% range for the true chance, given this many cases.
    low, high = beta.ppf([0.05, 0.95], arrived + 1, cases - arrived + 1)
    return ArrivalChance(arrived / cases, float(low), float(high), cases, arrived, name)
