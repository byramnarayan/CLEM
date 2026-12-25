"""
File:    app/api/v1/decision/services/planner/joint_risk.py
Feature: Decision card (4)
Purpose: Which late receipts, missing together, leave a payment short? CLEM does not assume that receipts are
         independent: banks can be late for the same reason.
"""
from itertools import combinations

from app.api.v1.estimates.services.balance_projector import Projection, Receipt

MOST_RECEIPTS = 10  # every combination of these is tested. Above it, the smaller receipts are taken as missing


def joint_view(certain: float, receipts: list[Receipt], middle: float) -> Projection:
    """
    certain: cash at the deadline, with approved funding and without any late receipt. middle: unplanned cash.
    The chance is given three times: with the plain average, and with the careful limits on both sides.
    """
    late = [r for r in receipts if r.late]
    without = certain + middle + sum(r.amount for r in receipts if not r.late)
    shortfall = max(0.0, -without)
    groups = smallest_groups(without, late)
    causes = [r.label for r in late if any(r in g for g in groups)]
    return Projection(
        shortfall=shortfall, causes=causes, exact=True, groups=[[r.label for r in late if r in g] for g in groups],
        chance=_chance(groups, lambda r: 1 - r.chance), low=_chance(groups, lambda r: 1 - r.high),
        high=_chance(groups, lambda r: 1 - r.low))


def smallest_groups(without: float, late: list[Receipt]) -> list[tuple[Receipt, ...]]:
    """The groups that break the payment, and of which every member is needed for that. () means: short in any case."""
    tested = sorted(late, key=lambda r: (-r.amount, r.id))[:MOST_RECEIPTS]
    spare = _cents(without) + sum(_cents(r.amount) for r in tested)  # what is left when all of these arrive
    if spare < 0:
        return [()]
    found = []
    for size in range(1, len(tested) + 1):
        for group in combinations(tested, size):
            missing = [_cents(r.amount) for r in group]
            if sum(missing) > spare >= sum(missing) - min(missing):
                found.append(group)
    return found


def _chance(groups: list[tuple[Receipt, ...]], missing) -> float:
    """For each group the lowest chance in it, added up to at most 100%."""
    return min(1.0, sum(min((missing(r) for r in group), default=1.0) for group in groups))


def _cents(value: float) -> int:
    return round(value * 100)
