"""
File:    app/api/v1/stress/services/saved_scenarios_view.py
Feature: Stress the day (10)
Purpose: Reads saved scenarios for the screen.
Moved:   from app/stress/scenarios/view.py. Only the imports changed.
"""
from collections import defaultdict

from sqlalchemy import select

from app.api.v1.stress.services.problems import read_problems
from app.api.v1.stress.services.result import test_day
from app.core.clock import local_today
from app.core.database import read_together
from app.core.errors import NotFound
from app.models import StressRun, StressScenario


def all_scenarios() -> list[dict]:
    """Every saved scenario with all its versions, newest first, and the runs of each version."""
    saved, runs = read_together(
        lambda s: list(s.scalars(
            select(StressScenario).order_by(StressScenario.number, StressScenario.version.desc()))),
        lambda s: list(s.execute(select(StressRun.id, StressRun.scenario_id, StressRun.run_by, StressRun.run_at,
                                        StressRun.result["headline"].astext.label("headline"))
                                 .order_by(StressRun.id.desc()).limit(200))))
    by_version = defaultdict(list)
    for run in runs:
        by_version[run.scenario_id].append(
            {"id": run.id, "run_by": run.run_by, "run_at": run.run_at, "headline": run.headline})
    groups: dict[int, list[dict]] = defaultdict(list)
    for row in saved:
        groups[row.number].append(version_view(row) | {"runs": by_version[row.id]})
    return [{**versions[0], "versions": versions} for versions in groups.values()]


def version_view(row: StressScenario) -> dict:
    return {"id": row.id, "number": row.number, "version": row.version, "name": row.name, "reason": row.reason,
            "review_on": row.review_on.isoformat(), "review_due": row.review_on < local_today(),
            "problems": row.problems, "saved_by": row.saved_by, "saved_at": row.saved_at}


def saved_run(run_id: int) -> dict:
    """One saved result, worked out again from its own saved data. The two must be the same."""
    def read(session):
        return session.execute(select(StressRun, StressScenario).join(
            StressScenario, StressScenario.id == StressRun.scenario_id).where(StressRun.id == run_id)).first()

    found = read_together(read)[0]
    if found is None:
        raise NotFound("This saved result")
    run, scenario = found
    again = test_day(run.picture, read_problems(**run.problems))
    return {"id": run.id, "scenario": version_view(scenario), "run_by": run.run_by, "run_at": run.run_at,
            "problems": run.problems, "result": run.result, "same": again == run.result, "picture": run.picture}
