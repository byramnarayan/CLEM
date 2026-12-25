"""
File:    app/api/v1/estimates/routes.py
Feature: Predict cash (3)
Purpose: The cash position address.
Moved:   from app/api/routes/overview.py. Only the file changed.
"""

from datetime import date

from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.estimates.services.earlier_position import earlier_position
from app.api.v1.estimates.services.position_view import position_view
from app.core.database import read_together
from app.worker.day import Day
from app.worker.earlier import days_known
from app.worker.engine import read_clock

router = APIRouter(tags=["Overview"])


def _today() -> Day:
    return Day(None, read_together(read_clock)[0]["now"])


@router.get("/position")
def position(user: CurrentUser) -> dict:
    return position_view(_today())


@router.get("/position/{day}")
def position_of_day(day: date, user: CurrentUser) -> dict:
    """An earlier day of a live system. It can only be read."""
    now = read_together(read_clock)[0]["now"]
    return read_together(lambda session: earlier_position(session, day, now))[0]


@router.get("/days")
def days(user: CurrentUser) -> dict:
    """Is this a live system, which day is it, and how far can people look back?"""
    now = read_together(read_clock)[0]["now"]
    return read_together(lambda session: days_known(session, now))[0]
