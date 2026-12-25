"""
File:    app/api/v1/proof/services/proof_view.py
Feature: Proof (9)
Purpose: What the model proof screen shows.
Moved:   from app/api/views/proof.py. Only the imports changed.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.proof.services.proof_run import latest, proof_jobs, shipped, unfinished
from app.api.v1.proof.services.ranking_test import ranking_test
from app.core.database import read_together
from app.models import ModelTest, ModelVersion


def proof_view() -> dict:
    forecast, agent, model = read_together(
        lambda s: latest(s, "forecast"), lambda s: latest(s, "agent"), _newest_model)
    return {"running": proof_jobs.busy, "ranking": ranking_test(),
            "forecast": _test("forecast", forecast), "agent": _test("agent", agent),
            "learning": model and {"version": model.version, "status": model.status, "metrics": model.metrics,
                                   "trained_at": model.trained_at}}


def _newest_model(session: Session) -> ModelVersion | None:
    """The model in use, or the newest one when none is in use."""
    return session.scalar(select(ModelVersion).order_by(
        (ModelVersion.status == "active").desc(), ModelVersion.version.desc()).limit(1))


def _test(kind: str, row: ModelTest | None) -> dict | None:
    """Null means that this test was never run. A running first test keeps the shipped result on screen."""
    running = proof_jobs.busy == kind
    if row and row.result:
        # "running" in the database without a job means that CLEM was closed during the test.
        status = "running" if running else "stopped" if row.status == "running" else row.status
        return {"status": status, "at": row.updated_at, "run_by": row.run_by, "note": row.note, "result": row.result,
                "shipped": False}
    saved = shipped(kind)
    if saved:
        status = "running" if running else "stopped" if unfinished(saved["result"]) else "finished"
        return {"status": status, "at": saved["at"], "run_by": saved["run_by"], "note": saved["note"],
                "result": saved["result"], "shipped": True}
    return None
