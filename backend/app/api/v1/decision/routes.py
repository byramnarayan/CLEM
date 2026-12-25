"""
File:    app/api/v1/decision/routes.py
Feature: Decision card (4)
Purpose: One plan for each account: the ranking, one plan with its timeline, "what if", and the comparison with the
         cards. A plan has no approval of its own. People propose and approve on the card of a linked case.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.decision.schemas import Trial
from app.api.v1.decision.services.planner.compare import compare
from app.api.v1.decision.services.planner.plan_view import all_plans, one_plan, what_if_plan
from app.api.v1.decision.services.planner.saved_plans import rebuilt
from app.core.database import read_together
from app.core.errors import NotFound
from app.worker.day import Day
from app.worker.engine import read_clock

router = APIRouter(prefix="/plans", tags=["Plans"])


def _today() -> Day:
    return Day(None, read_together(read_clock)[0]["now"])


@router.get("")
def plans(user: CurrentUser) -> dict:
    return all_plans(_today())


@router.get("/compare")
def side_by_side(user: CurrentUser) -> dict:
    """The old cards beside the new plan, with every difference. Nothing is saved."""
    return compare(_today())


@router.get("/{account_id}")
def plan(account_id: int, user: CurrentUser) -> dict:
    return one_plan(_today(), account_id)


@router.post("/{account_id}/what-if")
def what_if(account_id: int, body: Trial, user: CurrentUser) -> dict:
    """Try the plan with receipts that arrive or do not arrive. Nothing is saved."""
    return what_if_plan(_today(), account_id, body.arrives, body.missing)


@router.get("/{account_id}/check")
def check(account_id: int, user: CurrentUser) -> dict:
    """Build the saved plan again from its saved facts. The two must be the same."""
    saved = _today().plans.get(account_id)
    if saved is None:
        raise NotFound("A saved plan for this account")
    return {"version": saved.version, "same": rebuilt(saved) == saved.result}
