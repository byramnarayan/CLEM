from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.checks.service import run_checks

router = APIRouter(prefix="/checks", tags=["Checks"])


@router.get("")
def checks(user: CurrentUser) -> dict:
    """Runs every check now. Each answer is pass, fail or not checked."""
    return run_checks()
