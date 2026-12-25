"""Test 93: the demo script of the spec (section 9), from start to end, with the AI off."""
import io

from openpyxl import load_workbook

from app.core.config import get_settings
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.flows.test_planner import Desk, custody
from tests.flows.test_reliable_cash import M, camt, entry


def test_93_the_whole_story_without_ai(demo, client):  # noqa: F811
    assert get_settings().agent_enabled is False
    sign_in(client, "treasurer")

    # 1. A new day with two late receipts.
    assert client.post("/api/demo/reset", json={"day": "two_late"}).is_success
    client.post("/api/demo/jump", json={"to": "13:15"})
    desk = Desk(demo, client)

    # 2. The advice is to wait, with a time.
    first, second = desk.cases()
    assert first["card"]["headline"] == second["card"]["headline"] == "Wait. Decide by 13:30"

    # 3. Both receipts are in one plan, and a larger late receipt that nobody needs comes last.
    plan = desk.plan()
    payment = plan["payments"][0]
    assert (payment["shortfall"], payment["groups"], len(plan["cases"])) == (2 * M, [["EXT-1001", "EXT-1003"]], 2)
    ranking = client.get("/api/plans").json()["plans"]
    larger = next(p for p in ranking if any(r["amount"] == 9 * M for r in p["late"]))
    assert ranking[0]["account"] == "USD Custody" and larger["late"][0]["needed"] is False
    assert max(r["amount"] for r in ranking[0]["late"]) < 9 * M

    # 4. Tara proposes, Chirag approves, the bank confirms, and the payment leaves.
    client.post("/api/demo/jump", json={"to": "13:30"})
    case = desk.cases()[0]
    assert case["card"]["advice"] == "act"
    assert desk.propose(case, option=case["card"]["option"]).is_success
    assert desk.answer(case).is_success
    sign_in(client, "treasurer")
    assert client.post(f"/api/cases/{case['id']}/accept", json={}).status_code == 409  # nothing is confirmed yet
    client.post("/api/demo/jump", json={"to": "14:05"})
    assert demo.flow("EXT-2001").status == "settled"
    for found in (first, second):
        assert client.post(f"/api/cases/{found['id']}/accept", json={}).is_success
        shown = client.get(f"/api/cases/{found['id']}").json()
        assert shown["step"] == "closed" and all(p["result"] != "waiting" for p in shown["payments"])
        assert shown["outcome"]["shortfall_happened"] is True  # one decision covered both, so both were really short

    # 5. $50M arrives for a $5M receipt. $5M is matched and $45M is held.
    today, before = demo.at("12:00").date(), custody(client)["usable"]
    sign_in(client, "dataowner")

    def load(number: str, **line) -> None:
        answer = client.post("/api/bank-files", json={"format": "camt.054", "source": "Northgate Custody",
                                                      "text": camt(number, entry(today, ref=f"NTG-{number}", **line))})
        assert answer.is_success, answer.text
    load("N50", amount=50 * M, reference="EXT-1001")
    figures = next(a["figures"] for a in client.get("/api/position").json()["accounts"] if a["name"] == "USD Custody")
    assert (figures["usable"] - before, figures["under_review"]) == (5 * M, 45 * M)
    assert [c.type for c in demo.cases("overpayment")] == ["overpayment"]

    # 6. A receipt that is $25 short is paid, and $25 is a bank charge. No late case opens.
    load("N11", amount=11 * M - 25, reference="EXT-1002")
    flow = demo.flow("EXT-1002")
    assert (flow.status, flow.charge_amount) == ("settled", 25)
    client.post("/api/demo/jump", json={"to": "16:00"})
    assert not [c for c in demo.cases("late_receipt") if "Fenwick" in c.title]

    # 7. The same result on every screen.
    value = client.get("/api/value").json()
    counted = [v for v in value["cases"] if v["payment"] == "EXT-2001" and v["counted_with"] is None]
    assert len(counted) == 1 and counted[0]["shortfall"] == 2 * M and counted[0]["funded"]
    lines = client.get("/api/stress").json()["plans"]
    assert next(p for p in lines if p["account"] == "USD Custody")["usable"] == custody(client)["usable"]
    report = client.get(f"/api/cases/{case['id']}/report")
    words = [c.value for sheet in load_workbook(io.BytesIO(report.content)) for row in sheet for c in row]
    assert "EXT-2001" in words and "Chirag Patel" in words
    assert not [c for c in client.get("/api/checks").json()["checks"] if c["state"] == "fail"]
