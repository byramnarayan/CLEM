"""
File:    app/api/v1/stress/services/problems.py
Feature: Stress the day (10)
Purpose: The problems a person can choose, and what each one changes.
Moved:   from app/stress/calculate/problems.py. Only the imports changed.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.core.errors import ClemError


@dataclass(frozen=True)
class Problems:
    late_receipts: tuple[str, ...] = ()  # references of receipts that do not arrive today
    less_cash: Decimal = Decimal(0)  # per cent taken off the balance of every account
    feeds_down: tuple[str, ...] = ()  # codes of bank feeds that stop

    def as_dict(self) -> dict:
        return {"late_receipts": list(self.late_receipts), "less_cash": str(self.less_cash),
                "feeds_down": list(self.feeds_down)}


NO_PROBLEM = Problems()


def read_problems(late_receipts: list[str], less_cash: object, feeds_down: list[str]) -> Problems:
    """Sorted and without repeats, so the same choice always gives the same result."""
    try:
        share = Decimal(str(less_cash or 0))
    except InvalidOperation:
        share = Decimal("NaN")
    if not share.is_finite() or not 0 <= share <= 100:
        raise ClemError("Less cash must be between 0 and 100 per cent.", "bad_percentage")
    return Problems(tuple(sorted(set(late_receipts))), share.normalize() + 0, tuple(sorted(set(feeds_down))))


def notes(picture: dict, problems: Problems) -> list[str]:
    """Chosen problems that change nothing today must not look like a passed test."""
    waiting = {f["reference"] for f in picture["flows"] if f["direction"] == "in"}
    found = [f"{name} is not expected any more today, so making it late changes nothing."
             for name in problems.late_receipts if name not in waiting]
    late = [f["reference"] for f in picture["flows"] if f["direction"] == "in" and f["late"]]
    if late:
        found.append(f"{', '.join(late)} is already late, so CLEM does not count on it, with or without a problem."
                     if len(late) == 1 else
                     f"{', '.join(late)} are already late, so CLEM does not count on them, with or without a problem.")
    dark = [a for a in picture["accounts"] if not a["feed_ok"]]
    for name in sorted({a["feed_name"] for a in dark}):
        found.append(f"{name} is silent now, so CLEM cannot see money arrive on its accounts.")
    return found
