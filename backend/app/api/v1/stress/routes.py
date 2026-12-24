"""
File:    app/api/v1/stress/routes.py
Feature: Stress the day (10)
Purpose: Stress the day. These addresses never change a case, a payment, a clock or an approval.
Moved:   from app/api/routes/stress.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.stress.schemas import ProblemChoice, ScenarioChange, ScenarioSave
from app.api.v1.stress.service import run_scenario, save_scenario, saved_run, stress_page, try_problems

router = APIRouter(prefix="/stress", tags=["Stress the day"])


@router.get("")
def stress(user: CurrentUser) -> dict:
    """Today without any problem, the smallest problem that breaks each payment, and the saved scenarios."""
    return stress_page(user)


@router.post("/try")
def try_day(body: ProblemChoice, user: CurrentUser) -> dict:
    """Test a bad day. Nothing is saved."""
    return try_problems(body.read())


@router.post("/scenarios")
def save(body: ScenarioSave, user: CurrentUser) -> dict:
    return save_scenario(user, body.name, body.reason, body.review_on, body.problems.read())


@router.post("/scenarios/{number}/versions")
def change(number: int, body: ScenarioChange, user: CurrentUser) -> dict:
    """A change makes a new version. The old one stays readable."""
    return save_scenario(user, body.name, body.reason, body.review_on, body.problems.read(), number, body.seen_version)


@router.post("/versions/{scenario_id}/run")
def run(scenario_id: int, user: CurrentUser) -> dict:
    return run_scenario(user, scenario_id)


@router.get("/runs/{run_id}")
def one_run(run_id: int, user: CurrentUser) -> dict:
    """A saved result, worked out again from the data that was saved with it."""
    return saved_run(run_id)
