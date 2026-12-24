"""
File:    app/api/v1/stress/services/saved_scenarios.py
Feature: Stress the day (10)
Purpose: Saves scenarios and their runs. An old version is never changed.
Moved:   from app/stress/scenarios/save.py. Only the imports changed.
"""
from datetime import date

from sqlalchemy import func, select

from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.roles import need
from app.api.v1.stress.services.problems import NO_PROBLEM, Problems, read_problems
from app.api.v1.stress.services.result import test_day
from app.api.v1.stress.services.stress_run import check_feeds, picture_now
from app.core.clock import local_today, real_now
from app.core.errors import ClemError, Conflict, NotFound
from app.models import StressRun, StressScenario, User
from app.worker.engine import changing


def save_scenario(user: User, name: str, reason: str, review_on: date, problems: Problems,
                  number: int | None = None, seen_version: int | None = None) -> dict:
    """Without a number this is a new scenario. With one, it is the next version of that scenario."""
    need(user, "save_scenario")
    name = " ".join(name.split())
    if len(name) < 3:
        raise ClemError("Please give the scenario a name.", "need_name")
    reason = need_reason(reason)
    if review_on < local_today():
        raise ClemError("The review date cannot be in the past.", "bad_review_date")
    if problems == NO_PROBLEM:
        raise ClemError("Choose at least one problem before you save.", "no_problem")
    check_feeds(picture_now(), problems)
    with changing() as session:
        version = 1
        if number is None:
            number = (session.scalar(select(func.max(StressScenario.number))) or 0) + 1
        else:
            last = session.scalar(select(func.max(StressScenario.version)).where(StressScenario.number == number))
            if last is None:
                raise NotFound("This scenario")
            if last != seen_version:
                raise Conflict("Someone saved a newer version. Please look at it first.", "newer_version")
            version = last + 1
        row = StressScenario(number=number, version=version, name=name[:80], reason=reason[:400], review_on=review_on,
                             problems=problems.as_dict(), saved_by=user.name, saved_at=real_now())
        session.add(row)
        session.flush()
        return {"id": row.id, "number": number, "version": version}


def run_scenario(user: User, scenario_id: int) -> dict:
    """Anyone who is signed in can run a saved version, also when its review date has passed."""
    picture = picture_now()
    with changing() as session:
        scenario = session.get(StressScenario, scenario_id)
        if scenario is None:
            raise NotFound("This scenario")
        problems = read_problems(**scenario.problems)
        run = StressRun(scenario_id=scenario.id, run_by=user.name, run_at=real_now(), problems=scenario.problems,
                        picture=picture, result=test_day(picture, problems))
        session.add(run)
        session.flush()
        return {"id": run.id, "problems": run.problems, "result": run.result}
