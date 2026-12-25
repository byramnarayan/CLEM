"""The web addresses: sign-in, roles, and the main story from start to finish."""
import re

import pytest
from fastapi.testclient import TestClient

from app.api.deps import login_guard
from app.main import app


@pytest.fixture
def client(demo):
    login_guard._wrong.clear()
    return TestClient(app)  # without "with", so the clock thread does not start


def sign_in(client, name, password="clem-demo"):
    return client.post("/api/auth/login", json={"username": name, "password": password})


def test_everything_needs_a_sign_in(client):
    open_paths = {"/api/auth/login", "/api/auth/logout", "/api/auth/people", "/api/health"}
    for path, methods in app.openapi()["paths"].items():
        if path in open_paths:
            continue
        for method in methods:
            answer = client.request(method, re.sub(r"{\w+}", "1", path), json={})
            assert answer.status_code in (401, 422), (method, path, answer.status_code)


def test_wrong_passwords_are_slowed_down(client):
    for _ in range(5):
        assert sign_in(client, "treasurer", "guess").json()["code"] == "wrong_password"
    assert sign_in(client, "treasurer").json()["code"] == "too_many_tries"


def test_cookie_cannot_be_read_by_scripts(client):
    header = sign_in(client, "treasurer").headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header


def test_main_story(client):
    sign_in(client, "treasurer")
    assert client.get("/api/cases").json()["cases"] == []
    client.post("/api/demo/jump", json={"to": "14:00"})
    row = client.get("/api/cases").json()["cases"][0]
    assert row["critical"] and row["headline"] == "Borrow $3M"
    case = client.get(f"/api/cases/{row['id']}").json()
    assert case["can"]["propose"] and case["can"]["answer"] is None
    path = f"/api/cases/{row['id']}"
    assert client.post(f"{path}/propose", json={"card_version": case["card"]["version"], "option": "borrow"}).is_success
    sign_in(client, "checker")
    shown = client.get(path).json()
    assert client.post(f"{path}/proposals/{shown['can']['answer']}/answer",
                       json={"approve": True, "card_version": shown["card"]["version"]}).is_success
    client.post("/api/demo/jump", json={"to": "14:35"})
    sign_in(client, "treasurer")
    assert client.post(f"{path}/accept", json={}).is_success
    done = client.get(path).json()
    assert done["step"] == "closed" and done["outcome"]["actual_cost"] == pytest.approx(441.67)
    assert client.get(f"{path}/cards/1/check").json()["same"] is True


def test_what_if_changes_nothing(client):
    sign_in(client, "treasurer")
    client.post("/api/demo/jump", json={"to": "14:00"})
    version = client.get("/api/cases/1").json()["card"]["version"]
    answer = client.post(f"/api/cases/1/what-if?version={version}", json={"chance_not_arriving": 0.01}).json()
    assert answer["headline"] == "Wait and accept the risk"
    assert client.get("/api/cases/1").json()["card"]["version"] == version


def test_bank_file_is_counted_once(client, demo):
    from tests.unit.test_adapters import MT940
    today = demo.at("12:00")
    text = MT940.replace("C1500000,00NTRFALD-10221", "C10,00NTRFNEW-1").replace(
        "2601050105", f"{today:%y%m%d%m%d}").replace("260105", f"{today:%y%m%d}")
    sign_in(client, "treasurer")
    body = {"format": "mt940", "source": "Meridian Bank", "text": text}
    assert client.post("/api/bank-files", json=body).status_code == 403
    sign_in(client, "dataowner")
    assert client.post("/api/bank-files", json=body).json() == {"entries": 2, "new": 2, "already_known": 0}
    assert client.post("/api/bank-files", json=body).json() == {"entries": 2, "new": 0, "already_known": 2}
    text = text.replace("NOSTRO-USD-1", "NOPE").replace("STMT1", "S2")
    bad = client.post("/api/bank-files", json={**body, "text": text})
    assert bad.status_code == 400 and "Unknown account" in bad.json()["message"]


def test_a_bank_file_of_5_january_2026_is_held(client):
    from tests.unit.test_adapters import MT940
    sign_in(client, "dataowner")
    answer = client.post("/api/bank-files", json={"format": "mt940", "source": "Meridian Bank", "text": MT940}).json()
    assert [h["reason"] for h in answer.get("held", [])] == ["HELD_PRIOR_DAY", "HELD_PRIOR_DAY"]


@pytest.mark.parametrize("path", ["position", "feeds", "learning", "settings", "demo"])
def test_pages_load_after_a_busy_day(client, path):
    sign_in(client, "senior")
    client.post("/api/demo/jump", json={"to": "13:30"})
    for name in ("break_feed", "wrong_amount", "duplicate_credit", "unusual_cash", "many_late", "bank_reply"):
        assert client.post(f"/api/demo/play/{name}").is_success
    client.post("/api/demo/jump", json={"to": "14:30"})
    client.post("/api/demo/play/restore_feed")
    assert client.get(f"/api/{path}").is_success
    for row in client.get("/api/cases").json()["cases"]:
        assert client.get(f"/api/cases/{row['id']}").is_success


def test_a_missing_setting_gives_no_advice(client):
    from sqlalchemy import text

    from app.worker.engine import changing
    with changing() as session:
        session.execute(text("INSERT INTO clem.setting (key, version, value, set_by, approved_by, valid_from) "
                             "VALUES ('late_fixed_cost', 2, NULL, 'x', 'y', now())"))
    sign_in(client, "treasurer")
    client.post("/api/demo/jump", json={"to": "14:00"})
    card = client.get("/api/cases/1").json()["card"]
    assert card["advice"] == "no_advice" and card["shortfall"] == 3_000_000 and card["options"] == []
    assert "Cost of missing a fixed deadline" in card["notes"][0]
