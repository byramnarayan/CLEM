"""Stress the day on the demo day itself, through the web addresses."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import login_guard
from app.api.v1.simulator.services.seed import DAY_TABLES
from app.core.clock import local_today
from app.core.database import session_scope
from app.main import app
from app.setup import new_demo_day

LATER = (local_today() + timedelta(days=30)).isoformat()


@pytest.fixture
def client(demo):
    with session_scope() as session:
        session.execute(text("TRUNCATE clem.stress_run, clem.stress_scenario RESTART IDENTITY"))
    login_guard._wrong.clear()
    client = TestClient(app)
    client.sign_in = lambda name: client.post("/api/auth/login", json={"username": name, "password": "clem-demo"})
    client.sign_in("treasurer")
    return client


def live_records():
    """Everything CLEM works with, except the saved stress tests."""
    with session_scope() as session:
        return {name: session.execute(text(f'SELECT * FROM clem."{name}" ORDER BY 1')).all()
                for name in (*DAY_TABLES, "setting", "setting_change", "feed", "account", "feedback")}


@pytest.mark.parametrize("problems, expected", [
    ({}, []),
    ({"late_receipts": ["KST-88210"]}, [("CLR-4471", "fails", 3_000_000)]),
    ({"less_cash": 20}, [("MRG-9011", "fails", 1_200_000)]),
    ({"feeds_down": ["MERIDIAN"]}, [("CLR-4471", "cannot_confirm", 3_000_000)]),
    ({"late_receipts": ["KST-88210"], "less_cash": 20},
     [("CLR-4471", "fails", 4_000_000), ("MRG-9011", "fails", 1_200_000)]),
])
def test_the_five_rows_of_the_spec(client, problems, expected):
    answer = client.post("/api/stress/try", json=problems).json()["result"]
    assert [(p["reference"], p["answer"], p["short"]) for p in answer["payments"] if p["answer"] != "pays"] == expected
    assert not any(p["already"] for p in answer["payments"])
    if not expected:
        assert answer["headline"] == "Every payment still has enough cash."
    assert client.post("/api/stress/try", json=problems).json()["result"] == answer


def test_nothing_live_changes(client, demo):
    demo.go("13:30")
    before = live_records()
    assert client.get("/api/stress").is_success
    client.post("/api/stress/try", json={"late_receipts": ["ALD-10260"], "less_cash": 50, "feeds_down": ["HARBOR"]})
    saved = client.post("/api/stress/scenarios", json={
        "name": "Aldgate late", "reason": "It was late last week", "review_on": LATER,
        "problems": {"late_receipts": ["ALD-10260"]}}).json()
    assert client.post(f"/api/stress/versions/{saved['id']}/run").is_success
    assert live_records() == before


def test_the_tightest_payment_comes_first(client):
    rows = client.get("/api/stress").json()["smallest"]
    assert (rows[0]["reference"], rows[0]["room"], rows[0]["account"]) == ("MRG-9011", 1_200_000, "USD Custody")
    clearing = next(r for r in rows if r["reference"] == "CLR-4471")
    assert clearing["room"] == 3_000_000 and [r["reference"] for r in clearing["receipts"]] == ["KST-88210"]


def test_a_payment_that_fails_today_says_so(client, demo):
    demo.go("13:30")
    answer = client.post("/api/stress/try", json={"less_cash": 1}).json()["result"]
    assert next(p for p in answer["payments"] if p["reference"] == "CLR-4471")["already"] is True
    row = client.get("/api/stress").json()["smallest"][0]
    assert (row["reference"], row["already"], row["short"]) == ("CLR-4471", True, 3_000_000)


def test_after_the_last_payment_there_is_nothing_to_test(client, demo):
    demo.go("17:30")
    page = client.get("/api/stress").json()
    assert page["today"]["payments"] == [] == page["smallest"]


@pytest.mark.parametrize("body, words", [
    ({"less_cash": -1}, "between 0 and 100"), ({"less_cash": 101}, "between 0 and 100"),
    ({"feeds_down": ["NOPE"]}, "does not exist")])
def test_bad_choices_are_refused(client, body, words):
    answer = client.post("/api/stress/try", json=body)
    assert answer.status_code == 400 and words in answer.json()["message"]


def scenario(**changes):
    return {"name": "Kestrel is late", "reason": "It was late three times this month", "review_on": LATER,
            "problems": {"late_receipts": ["KST-88210"]}} | changes


def test_versions_stay_readable_and_only_two_roles_save(client):
    for name in ("analyst", "checker", "dataowner", "modelowner"):
        client.sign_in(name)
        assert client.post("/api/stress/scenarios", json=scenario()).status_code == 403
    client.sign_in("treasurer")
    first = client.post("/api/stress/scenarios", json=scenario()).json()
    change = scenario(name="Kestrel late and less cash", seen_version=1,
                      problems={"late_receipts": ["KST-88210"], "less_cash": 20})
    client.sign_in("senior")
    assert client.post("/api/stress/scenarios/1/versions", json=change).json()["version"] == 2
    assert client.post("/api/stress/scenarios/1/versions", json=change).json()["code"] == "newer_version"
    saved = client.get("/api/stress").json()["scenarios"][0]
    assert saved["version"] == 2 and [v["name"] for v in saved["versions"]][1] == "Kestrel is late"
    client.sign_in("analyst")  # anyone can run, also an old version
    run = client.post(f"/api/stress/versions/{first['id']}/run").json()
    assert run["result"]["payments"][0]["short"] == 3_000_000


@pytest.mark.parametrize("change", [{"name": " "}, {"reason": ""}, {"review_on": "2020-01-01"}, {"problems": {}}])
def test_a_scenario_needs_everything(client, change):
    assert client.post("/api/stress/scenarios", json=scenario(**change)).status_code == 400


def test_a_saved_result_can_be_checked_after_a_new_day(client, demo):
    saved = client.post("/api/stress/scenarios", json=scenario()).json()
    run = client.post(f"/api/stress/versions/{saved['id']}/run").json()
    demo.go("14:35")
    new_demo_day()
    again = client.get(f"/api/stress/runs/{run['id']}").json()
    assert again["same"] is True and again["result"] == run["result"]
    assert again["picture"]["accounts"][0]["balance"] == "5000000.00"
    assert client.get("/api/stress/runs/99").status_code == 404


def test_a_passed_review_date_is_shown_and_the_test_still_runs(client):
    saved = client.post("/api/stress/scenarios", json=scenario()).json()
    with session_scope() as session:
        session.execute(text("UPDATE clem.stress_scenario SET review_on = '2020-01-01'"))
    assert client.get("/api/stress").json()["scenarios"][0]["review_due"] is True
    assert client.post(f"/api/stress/versions/{saved['id']}/run").is_success


def test_an_old_database_gets_the_new_setting(demo):
    from app.api.v1.simulator.services.seed import add_new_settings
    with session_scope() as session:
        session.execute(text("DELETE FROM clem.setting WHERE key = 'realistic_loss_share'"))
    for _ in range(2):  # safe to run at every start
        with session_scope() as session:
            add_new_settings(session)
    with session_scope() as session:
        assert session.scalar(text("SELECT count(*) FROM clem.setting WHERE key = 'realistic_loss_share'")) == 1
