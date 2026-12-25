"""
File:    app/api/v1/estimates/services/balance_projector.py
Feature: Predict cash (3)
Purpose: Works out the balance at a payment deadline, and the chance that it is too low.
Moved:   from app/estimates/position/projector.py. Only the imports changed.
"""
from dataclasses import dataclass
from itertools import product

import numpy as np

DRAWS = 2000
EXACT_LIMIT = 10
SPREAD_80 = 2.563  # width of the middle 80% of a normal curve, in standard deviations


@dataclass(frozen=True)
class Receipt:
    """Money that may or may not arrive before the deadline."""

    id: int
    label: str
    amount: float
    late: bool
    chance: float
    low: float
    high: float


@dataclass(frozen=True)
class Projection:
    shortfall: float  # if no late receipt arrives and everything else goes to plan
    chance: float  # chance of a shortfall
    low: float
    high: float
    causes: list[str]
    exact: bool
    groups: list[list[str]] | None = None  # which late receipts break it together. Only for an account plan


def project(certain: float, receipts: list[Receipt], unscheduled: list[dict],
            seed: int) -> Projection:
    """
    certain: confirmed balance, plus confirmed funding, minus payments up to the deadline.
    unscheduled: forecast for each remaining time slot, as {low, middle, high}.
    """
    middle = sum(slot["middle"] for slot in unscheduled)
    base = certain + middle + sum(r.amount for r in receipts if not r.late)
    shortfall = max(0.0, -base)
    late = [r for r in receipts if r.late]
    causes = [r.label for r in late if shortfall > 0 and base + r.amount >= 0]
    if shortfall > 0 and not causes and base + sum(r.amount for r in late) >= 0:
        causes = [r.label for r in late]

    exact = not unscheduled and len(receipts) <= EXACT_LIMIT

    def risk(chances: list[float]) -> float:
        if exact:
            return _exact(certain, receipts, chances)
        return _simulate(certain, receipts, chances, unscheduled, seed)

    return Projection(
        shortfall=shortfall,
        chance=risk([r.chance for r in receipts]),
        low=risk([r.high if r.late else r.chance for r in receipts]),
        high=risk([r.low if r.late else r.chance for r in receipts]),
        causes=causes,
        exact=exact,
    )


def _exact(certain: float, receipts: list[Receipt], chances: list[float]) -> float:
    total = 0.0
    for arrived in product((0, 1), repeat=len(receipts)):
        weight = 1.0
        balance = certain
        for came, receipt, chance in zip(arrived, receipts, chances, strict=True):
            weight *= chance if came else 1 - chance
            balance += receipt.amount * came
        if balance < 0:
            total += weight
    return total


def _simulate(certain: float, receipts: list[Receipt], chances: list[float],
              unscheduled: list[dict], seed: int) -> float:
    random = np.random.default_rng(seed)
    balance = np.full(DRAWS, float(certain))
    for receipt, chance in zip(receipts, chances, strict=True):
        balance += receipt.amount * (random.random(DRAWS) < chance)
    if unscheduled:
        spreads = np.array([(s["high"] - s["low"]) / SPREAD_80 for s in unscheduled])
        # Slots on one day tend to move together, so half of the spread is shared.
        spread = float(np.sqrt(0.5 * spreads.sum() ** 2 + 0.5 * (spreads**2).sum()))
        balance += sum(s["middle"] for s in unscheduled) + random.normal(0, 1, DRAWS) * spread
    return float((balance < 0).mean())
