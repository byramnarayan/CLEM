"""
File:    app/api/v1/checks/routes.py
Feature: Checks and report (11)
Moved:   from app/api/routes/checks.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.checks.service import run_checks

router = APIRouter(prefix="/checks", tags=["Checks"])


@router.get("")
def checks(user: CurrentUser) -> dict:
    """Runs every check now. Each answer is pass, fail or not checked."""
    return run_checks()
