from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.value.service import value_today

router = APIRouter(prefix="/value", tags=["Business value"])


@router.get("")
def value(user: CurrentUser) -> dict:
    """Cash at risk, cost of the fix, cost avoided and time to decide, for today."""
    return value_today()
