"""Spec 1.5: results are saved, and the screen says honestly what was not tested."""
import json
import time

import pytest

from app.api.v1.proof.services import proof_run as service
from app.api.v1.proof.services import proof_view as view
from app.core.database import session_scope
from app.models import ModelTest, User
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.unit.test_proof import GoodModel


@pytest.fixture(autouse=True)
def nothing_saved(database, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "SAVED", tmp_path)
    with session_scope() as session:
        session.query(ModelTest).delete()


def _wait():
    for _ in range(100):
        if not service.proof_jobs.busy:
            return
        time.sleep(0.05)
    raise AssertionError("the test did not finish")


def test_a_test_that_never_ran_has_no_figure(client):  # noqa: F811
    sign_in(client, "analyst")
    shown = client.get("/api/proof").json()
    assert shown["forecast"] is None and shown["agent"] is None and shown["learning"] is None


def test_only_the_model_owner_can_run_a_test(client):  # noqa: F811
    sign_in(client, "analyst")
    assert client.post("/api/proof/forecast/run").status_code == 403
    sign_in(client, "modelowner")
    assert client.post("/api/proof/agent/run").json()["code"] == "no_agent"
    assert client.post("/api/proof/other/run").status_code == 400


def test_the_forecast_result_is_saved(client):  # noqa: F811
    sign_in(client, "modelowner")
    assert client.post("/api/proof/forecast/run").is_success
    _wait()
    shown = client.get("/api/proof").json()["forecast"]
    assert shown["status"] == "finished" and "Chronos was not tested" in shown["note"]
    assert shown["result"]["models"][0]["score"] == 6282


def test_a_stopped_agent_test_shows_how_far_it_came_and_continues(demo, monkeypatch):
    owner = next(u for u in demo.users.values() if u.role == "model_owner")
    assert isinstance(owner, User)
    monkeypatch.setattr("app.api.v1.proof.services.agent_test.PAUSE", 0)
    monkeypatch.setattr("app.api.v1.proof.services.agent_test.SECOND_TRY", 0)
    model = GoodModel(answers=12)
    monkeypatch.setattr(service, "get_client", lambda: model)
    service.proof_jobs.start("agent", owner)
    _wait()
    shown = view.proof_view()["agent"]
    assert shown["status"] == "stopped" and shown["result"]["summary"]["tested"] == 12
    model.answers = 99
    service.proof_jobs.start("agent", owner)
    _wait()
    shown = view.proof_view()["agent"]
    assert shown["status"] == "finished" and shown["result"]["summary"]["tested"] == 20
    assert len(demo.rows(ModelTest)) == 1


def test_the_unfinished_result_that_came_with_clem_is_continued(demo, monkeypatch, tmp_path):
    from app.api.v1.proof.services.agent_cases import CASES
    from app.api.v1.proof.services.agent_score import summary
    from app.api.v1.proof.services.agent_test import run_cases
    rows: list = []
    run_cases(GoodModel(answers=2), [], lambda new: rows.__setitem__(slice(None), new), lambda _: None)
    result = {"cases": rows, "summary": summary(rows)}
    saved = {"at": "2026-12-24T11:00:00+00:00", "run_by": "us", "note": "", "result": result}
    (tmp_path / "agent.json").write_text(json.dumps(saved))
    shown = view.proof_view()["agent"]
    assert shown["status"] == "stopped" and shown["shipped"] and shown["result"]["summary"]["tested"] == 2
    monkeypatch.setattr("app.api.v1.proof.services.agent_test.PAUSE", 0)
    monkeypatch.setattr(service, "get_client", lambda: GoodModel())
    service.proof_jobs.start("agent", next(u for u in demo.users.values() if u.role == "model_owner"))
    _wait()
    shown = view.proof_view()["agent"]
    assert not shown["shipped"] and len(shown["result"]["cases"]) == len(CASES)
