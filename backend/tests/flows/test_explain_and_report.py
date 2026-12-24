"""The "How is this calculated?" notes and the Excel report use the numbers of the case."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.api.deps import login_guard
from app.main import app
from app.models import Setting
from app.worker.engine import changing


@pytest.fixture
def client(demo):
    login_guard._wrong.clear()
    client = TestClient(app)
    client.post("/api/auth/login", json={"username": "treasurer", "password": "clem-demo"})
    return client


def by_title(notes):
    return {n["title"]: {f["name"]: f["value"] for f in n["figures"]} for n in notes}


def test_every_note_has_a_rule_numbers_and_a_limit(client, demo):
    demo.play("low_borrowing").go("14:00")
    notes = client.get("/api/cases/1").json()["card"]["explain"] + client.get("/api/value").json()["explain"] \
        + client.get("/api/stress").json()["explain"]
    assert len(notes) >= 12
    assert all(n["formula"] and n["limit"] and n["figures"] for n in notes)
    words = by_title(notes)
    assert words["Shortfall"]["Shortfall"] == "$3M" and words["Decide by"]["Decide by"] == "14:00"
    assert words["Cost if the payment is missed"]["Cost"] == "$25,833.33"
    assert any(name.startswith("Borrow $1.") for name in words["Combined plan"])


def test_a_changed_setting_changes_the_note(client, demo):
    with changing() as session:
        for key, value in (("late_fixed_cost", 40_000), ("realistic_loss_share", 20)):
            session.add(Setting(key=key, version=2, value=value, set_by="a", approved_by="b",
                                valid_from=demo.at("08:00")))
    demo.go("14:00")
    words = by_title(client.get("/api/cases/1").json()["card"]["explain"])
    assert words["Cost if the payment is missed"]["Fixed cost (a setting)"] == "$40,000.00"
    words = by_title(client.get("/api/value").json()["explain"])
    assert words["Cost avoided"]["Cost of missing a fixed deadline (a setting)"] == "$40,000"
    stress = by_title(client.get("/api/stress").json()["explain"])["The smallest problem that breaks a payment"]
    assert stress["Largest realistic loss (a setting)"].startswith("20%")


def test_the_report_has_the_decision_evidence_and_approvals(client, demo):
    case = demo.play("low_borrowing").go("14:00").case()
    demo.propose("treasurer", case, "plan")
    demo.answer("checker", case)
    demo.play("bank_reply").go("14:35")
    answer = client.get("/api/cases/1/report")
    assert answer.is_success and "CLEM-case-1.xlsx" in answer.headers["content-disposition"]
    book = load_workbook(BytesIO(answer.content))
    assert book.sheetnames == ["Decision", "Evidence", "Approvals", "History"]
    text = {name: "\n".join(str(c.value) for row in book[name].iter_rows() for c in row if c.value is not None)
            for name in book.sheetnames}
    assert "The card that people decided on: card" in text["Decision"] and "The newest card" in text["Decision"]
    assert "How is this calculated? Combined plan" in text["Decision"]
    assert "What really happened" in text["Decision"] and "KST-88210" in text["Evidence"]
    assert "under review by our compliance team" in text["Evidence"]
    assert "Part: Borrow $1." in text["Approvals"] and "Done" in text["Approvals"]
    assert {u.name for u in (demo.users["treasurer"], demo.users["checker"])} <= set(text["Approvals"].split("\n"))


def test_bank_text_never_becomes_a_formula(client, demo):
    from app.api.v1.report.services.workbook import Report
    report = Report()
    report.sheet("X", [10], [("t", [], [["=1+1"]])])
    cell = load_workbook(BytesIO(report.as_bytes()))["X"]["A2"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")


@pytest.mark.parametrize("play", ["wrong_amount", "break_feed", "duplicate_credit", "many_late", "flexible_deadline"])
def test_every_kind_of_case_has_notes_and_a_report(client, demo, play):
    demo.go("13:20").play(play).go("14:10")
    for row in client.get("/api/cases").json()["cases"]:
        assert client.get(f"/api/cases/{row['id']}").is_success
        assert client.get(f"/api/cases/{row['id']}/report").is_success
