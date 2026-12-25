"""
File:    app/api/v1/value/routes.py
Feature: Value (8)
Moved:   from app/api/routes/value.py. Only the imports changed.
"""
from datetime import date

from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.value.service import value_today

router = APIRouter(prefix="/value", tags=["Business value"])


@router.get("")
def value(user: CurrentUser, day: date | None = None) -> dict:
    """Cash at risk, cost of the fix, cost avoided and time to decide, for today or an earlier day."""
    return value_today(day)
