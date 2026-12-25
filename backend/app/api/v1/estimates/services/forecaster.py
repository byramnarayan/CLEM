"""
File:    app/api/v1/estimates/services/forecaster.py
Feature: Predict cash (3)
Purpose: Picks the forecast for each account and finds cash that is outside its usual range.
Moved:   from app/estimates/flows/service.py. Only the imports changed.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.api.v1.estimates.services import forecast_baseline as baseline
from app.api.v1.estimates.services.chronos_forecast import chronos
from app.core.clock import at_local, zone
from app.core.config import get_settings

log = logging.getLogger(__name__)

SLOT = timedelta(minutes=30)
DAY_START = "08:00"
SLOTS_PER_DAY = 20  # 08:00 to 18:00


@dataclass(frozen=True)
class FlowForecast:
    model: str
    slots: list[dict]
    with_marks: bool = False  # it knew more about the day than past cash


def slot_start(now: datetime, position: int) -> datetime:
    day = now.astimezone(zone()).date()
    return at_local(day, DAY_START) + SLOT * position


def slots_done(now: datetime) -> int:
    passed = int((now - slot_start(now, 0)) / SLOT)
    return min(max(passed, 0), SLOTS_PER_DAY)


def sums_by_slot(now: datetime, movements: list[tuple[datetime, float]], slots: int) -> list[float]:
    totals = [0.0] * slots
    for moment, amount in movements:
        position = int((moment - slot_start(now, 0)) / SLOT)
        if 0 <= position < slots:
            totals[position] += amount
    return totals


def make_forecast(days: list[list[float]], today: list[float], now: datetime,
                  marks: list[dict] | None = None) -> FlowForecast:
    """`marks` holds what is known about each past day and about today, for an account where a person turned it on."""
    done = len(today)
    if done >= SLOTS_PER_DAY or len(days) < 5:
        return FlowForecast("none", [])
    model, rows, with_marks = baseline.NAME, None, False
    if get_settings().forecaster in ("auto", "chronos") and chronos.ready:
        try:
            rows = _with_marks(days, today, marks) if marks else None
            with_marks = rows is not None
            rows = rows or chronos.forecast(days, today, SLOTS_PER_DAY)
            model = chronos.name
        except Exception as error:  # the case must continue without Chronos
            log.warning("Chronos failed, using the simple forecast: %s", error)
    if rows is None:
        rows = baseline.forecast(days, today, SLOTS_PER_DAY)
    slots = [{"start": slot_start(now, done + i).isoformat(), **{k: round(v, 2) for k, v in r.items()}}
             for i, r in enumerate(rows)]
    return FlowForecast(model, slots, with_marks)


def _with_marks(days: list[list[float]], today: list[float], marks: list[dict]) -> list[dict] | None:
    try:
        return chronos.forecast_many([(days, today, marks)], SLOTS_PER_DAY)[0]
    except Exception as error:  # then Chronos goes on without it, as before
        log.warning("Chronos failed with the extra knowledge: %s", error)
        return None


def usual_range(days: list[list[float]], position: int) -> tuple[float, float]:
    """The range that covers nearly all past days for this time slot."""
    values = sorted(day[position] for day in days)
    middle = values[len(values) // 2]
    spread = (values[int(len(values) * 0.9)] - values[int(len(values) * 0.1)]) or 1.0
    return middle - 1.5 * spread, middle + 1.5 * spread
