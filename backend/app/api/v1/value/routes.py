"""
File:    app/api/v1/value/routes.py
Feature: Value (8)
Moved:   from app/api/routes/value.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.value.service import value_today

router = APIRouter(prefix="/value", tags=["Business value"])


@router.get("")
def value(user: CurrentUser) -> dict:
    """Cash at risk, cost of the fix, cost avoided and time to decide, for today."""
    return value_today()
