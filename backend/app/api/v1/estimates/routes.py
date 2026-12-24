"""
File:    app/api/v1/estimates/routes.py
Feature: Predict cash (3)
Purpose: The cash position address.
Moved:   from app/api/routes/overview.py. Only the file changed.
"""

from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.estimates.services.position_view import position_view
from app.core.database import read_together
from app.worker.day import Day
from app.worker.engine import read_clock

router = APIRouter(tags=["Overview"])


def _today() -> Day:
    return Day(None, read_together(read_clock)[0]["now"])


@router.get("/position")
def position(user: CurrentUser) -> dict:
    return position_view(_today())
