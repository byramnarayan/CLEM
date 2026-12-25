"""Phase 5, account planner: tests 32 to 37 and 86 to 89 on a real day (docs/specs/clem-phases-4-5-7-spec.md)."""
import pytest
from sqlalchemy import text

from app.core.database import session_scope
from app.models import AppState, Plan, PlanCase, Proposal, Setting, SimEvent
from app.setup import new_demo_day
from app.worker.engine import change_now, changing
from tests.flows.clean_day import ACCOUNT, start_clean_day
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.flows.test_reliable_cash import M, camt, entry

# USD Custody has $12M. A and B are late together, and $14M must leave at 14:00.
TWO_LATE = (("A-3", "Marlow Savings", "in", "3000000.00", "12:45", "no"),
            ("B-4", "Oakhurst Bank", "in", "4000000.00", "12:45", "no"),
            ("PAY-14", "Continental Clearing", "out", "14000000.00", "14:00", "yes"))
LATER = ("PAY-3", "Continental Clearing", "out", "3000000.00", "14:20", "yes")


def turn_on(on=True) -> None:
    """What the start of the day does when the setting says so."""
    with changing() as session:
        session.merge(AppState(key="planner", value={"on": on}))


def custody(client):  # noqa: F811
    return next(p for p in client.get("/api/plans").json()["plans"] if p["account"] == "USD Custody")


class Desk:
    def __init__(self, demo, client) -> None:  # noqa: F811
        self.demo, self.web = demo, client
        self.account_id = custody(client)["account_id"]

    def plan(self) -> dict:
        return self.web.get(f"/api/plans/{self.account_id}").json()

    def cases(self) -> list[dict]:
        """The cases of this account. The demo day has one more, on another account."""
        ids = [c["id"] for c in self.plan()["cases"]]
        return [self.web.get(f"/api/cases/{i}").json() for i in ids]

    def propose(self, case, option="borrow", who="treasurer", **change):
        sign_in(self.web, who)
        return self.web.post(f"/api/cases/{case['id']}/propose", json={
            "card_version": case["card"]["version"], "plan_version": case["plan_version"], "option": option,
            "reason": "Needed for the 14:00 payment", **change})

    def answer(self, case, who="checker", **change):
        sign_in(self.web, who)
        case = self.web.get(f"/api/cases/{case['id']}").json()
        waiting = next(p for p in case["proposals"] if p["status"] == "pending")
        return self.web.post(f"/api/cases/{case['id']}/proposals/{waiting['id']}/answer", json={
            "approve": True, "card_version": case["card"]["version"], "plan_version": case["plan_version"], **change})


@pytest.fixture
def desk(demo, client):  # noqa: F811
    turn_on()
    start_clean_day(demo, (*TWO_LATE, LATER))
    demo.go("13:15")
    sign_in(client, "treasurer")
    return Desk(demo, client)


# --- one plan for the account ---

def test_32_two_late_receipts_are_one_plan_with_two_cases(desk):
    plan = desk.plan()
    first = plan["payments"][0]
    assert (first["reference"], first["shortfall"], first["groups"]) == ("PAY-14", 2 * M, [["A-3", "B-4"]])
    assert [c["title"] for c in plan["cases"]] == ["$3M from Marlow Savings is late", "$4M from Oakhurst Bank is late"]
    assert first["amount"] == 14 * M  # what the payment needs, not what the fix brings
    assert plan["on"] and plan["version"] == 1
    cards = [c["card"] for c in desk.cases()]
    assert [c["headline"] for c in cards] == ["Wait. Decide by 13:30"] * 2
    assert {c["chance_used"] for c in cards} == {first["chance_used"]}
    saved = next(p for p in desk.demo.rows(Plan) if p.account_id == desk.account_id)
    linked = desk.demo.rows(PlanCase, order=PlanCase.case_id)
    assert [p.case_id for p in linked if p.plan_id == saved.id] == [c["id"] for c in plan["cases"]]


def test_33_when_one_of_them_arrives_nothing_is_needed(desk):
    sign_in(desk.web, "dataowner")
    lines = camt("N1", entry(desk.demo.at("12:00").date(), amount=4 * M, reference="B-4"))
    desk.web.post("/api/bank-files", json={"format": "camt.054", "source": "Northgate Custody", "text": lines})
    plan = desk.plan()
    assert plan["payments"][0]["advice"] == "no_action" and plan["payments"][0]["shortfall"] == 0
    assert plan["payments"][1]["shortfall"] == 1 * M  # 16 - 14 - 3


def test_34_first_two_million_then_three(desk):
    assert [p["shortfall"] for p in desk.plan()["payments"]] == [2 * M, 3 * M]


def test_the_switches_try_the_plan_and_save_nothing(desk):
    before = len(desk.demo.rows(Plan))
    ask = f"/api/plans/{desk.account_id}/what-if"
    shown = desk.web.post(ask, json={"arrives": ["A-3", "B-4"]}).json()
    assert shown["trial"] and [p["at_risk"] for p in shown["payments"]] == [False, False]
    worst = desk.web.post(ask, json={"missing": ["A-3", "B-4"]}).json()["payments"][0]
    assert (worst["chance_used"], worst["shortfall"]) == (1, 2 * M)
    assert len(desk.demo.rows(Plan)) == before


def test_a_saved_plan_can_be_built_again(desk):
    assert desk.web.get(f"/api/plans/{desk.account_id}/check").json() == {"version": 1, "same": True}


def test_87_a_larger_late_receipt_that_no_payment_needs_comes_last(demo, client):  # noqa: F811
    turn_on()
    start_clean_day(demo, TWO_LATE)
    from app.api.v1.facts.services.readers.file_upload import load_file
    from tests.flows.clean_day import HEAD
    today = demo.at("12:00").date()
    load_file("expected_flows", "nine.csv", f"{HEAD}\nC-9,OPS-USD-1,Fenwick Trust,in,Trade,9000000.00,USD,{today},"
              "12:45,no,".encode(), "1,234.56")
    demo.go("13:30")
    sign_in(client, "treasurer")
    plans = client.get("/api/plans").json()["plans"]
    assert plans[0]["account"] == "USD Custody"
    ops = next(p for p in plans if p["account"] == "USD Operations")
    assert (ops["late"][0]["amount"], ops["late"][0]["needed"]) == (9 * M, False)
    assert plans.index(ops) > 0 and not any(p["at_risk"] for p in ops["payments"])


# --- one approval path ---

def test_only_an_action_that_is_due_now_can_be_proposed(desk):
    refused = desk.propose(desk.cases()[0])
    assert (refused.status_code, refused.json()["code"]) == (409, "not_due")
    desk.demo.go("13:30")
    assert desk.cases()[0]["card"]["advice"] == "act"
    assert desk.propose(desk.cases()[0]).status_code == 200


def test_one_approval_covers_both_cases(desk):
    desk.demo.go("13:30")
    first, second = desk.cases()
    assert desk.propose(first).status_code == 200
    assert desk.propose(desk.cases()[1]).json()["code"] == "already_proposed"
    assert desk.answer(first).status_code == 200
    saved = desk.demo.rows(Proposal)
    assert len(saved) == 1 and saved[0].plan_id is not None
    history = desk.web.get(f"/api/cases/{second['id']}").json()["timeline"]
    assert any(f"Decided together with case {first['id']}" in e["text"] for e in history)
    plan = desk.plan()
    assert [p["shortfall"] for p in plan["payments"]] == [0, 3 * M]  # the next gap is on both cases now
    assert plan["version"] > 1 and {c["card"]["payment"]["reference"] for c in desk.cases()} == {"PAY-3"}


def test_88_a_plan_that_changed_is_refused_with_the_new_plan(desk):
    desk.demo.go("13:30")
    case = desk.cases()[0]
    assert desk.propose(case).status_code == 200
    refused = desk.answer(case, plan_version=case["plan_version"] - 1)
    body = refused.json()
    assert (refused.status_code, body["code"], body["plan"]["version"]) == (409, "stale_plan", case["plan_version"])
    assert body["plan"]["payments"][0]["shortfall"] == 2 * M
    assert desk.demo.rows(Proposal)[0].status == "pending"
    assert desk.answer(case, plan_version=None).status_code == 409  # a screen that shows no plan cannot approve one


def test_a_new_payment_changes_the_plan_but_not_an_open_proposal(desk):
    desk.demo.go("13:30")
    case = desk.cases()[0]
    desk.propose(case)
    with changing() as session:
        session.execute(text("UPDATE clem.expected_flow SET amount = 5000000 WHERE reference = 'PAY-3'"))
    change_now(lambda p: None)
    assert desk.demo.rows(Proposal)[0].status == "pending"
    assert desk.answer(case, plan_version=case["plan_version"]).json()["code"] == "stale_plan"
    assert desk.answer(case).status_code == 200


def test_what_is_left_to_borrow_goes_down_with_each_loan(desk):
    with changing() as session:
        session.add(Setting(key="borrow_limit", version=2, value=4 * M, set_by="a", approved_by="b",
                            valid_from=desk.demo.at("08:00")))
    desk.demo.go("13:30")
    desk.propose(desk.cases()[0])
    desk.answer(desk.cases()[0])
    second = desk.plan()["payments"][1]
    borrow = next(o for o in second["options"] if o["id"] == "borrow")
    assert not borrow["available"] and borrow["why_not"] == "Only $2M can be borrowed today"


def test_cash_that_is_not_ours_is_never_moved(desk):
    def spare():
        options = desk.plan()["payments"][0]["options"]
        return next(o["label"] for o in options if o["id"] == "own_cash")
    with changing() as session:
        session.execute(text("UPDATE clem.account SET opening_balance = 9000000 WHERE code = 'OPS-USD-1'"))
        session.execute(text("DELETE FROM clem.app_state WHERE key = 'reference_mark'"))
    from app.reference_cache import reference_cache
    reference_cache.clear()
    try:
        assert "USD Operations" in spare()
        with changing() as session:
            session.execute(text("UPDATE clem.account SET may_move = false WHERE code = 'OPS-USD-1'"))
        reference_cache.clear()
        assert "USD Operations" not in spare()
    finally:
        with changing() as session:
            session.execute(text("UPDATE clem.account SET opening_balance = 2600000, may_move = true "
                                 "WHERE code = 'OPS-USD-1'"))
        reference_cache.clear()


def test_the_loan_arrives_and_both_cases_can_close(demo, client):  # noqa: F811
    turn_on()
    start_clean_day(demo, TWO_LATE)
    demo.go("13:30")
    sign_in(client, "treasurer")
    desk = Desk(demo, client)
    first, second = desk.cases()
    desk.propose(first)
    assert desk.answer(first).status_code == 200
    demo.go("14:05")
    assert demo.flow("PAY-14").status == "settled"
    assert [c["step"] for c in (client.get(f"/api/cases/{i}").json() for i in (first["id"], second["id"]))] == [
        "accepting", "accepting"]
    value = client.get("/api/value").json()
    counted = [c for c in value["cases"] if c["id"] in (first["id"], second["id"])]
    assert sorted(c["counted_with"] is None for c in counted) == [False, True]  # one shortage is counted once


# --- the daily limit of a checker ---

def test_37_two_halves_cannot_go_around_the_limit(demo, client):  # noqa: F811
    start_clean_day(demo, (("PAY-18", "Continental Clearing", "out", "18000000.00", "14:00", "yes"),
                           ("PAY-6", "Continental Clearing", "out", "6000000.00", "14:20", "yes"),
                           ("A-6", "Marlow Savings", "in", "12000000.00", "12:45", "no")))
    demo.go("13:35")
    case = next(c for c in demo.cases("late_receipt") if "Marlow" in c.title)
    for who, status in (("checker", 200), ("checker", 403), ("senior", 200)):
        sign_in(client, "treasurer")
        shown = client.get(f"/api/cases/{case.id}").json()
        assert shown["card"]["shortfall"] == 6 * M
        if not any(p["status"] == "pending" for p in shown["proposals"]):
            assert client.post(f"/api/cases/{case.id}/propose", json={
                "card_version": shown["card"]["version"], "option": "borrow", "reason": ""}).status_code == 200
        sign_in(client, who)
        shown = client.get(f"/api/cases/{case.id}").json()
        if status == 403:
            assert shown["approved_today"] == {"total": 6 * M, "limit": 10 * M}
        waiting = next(p for p in shown["proposals"] if p["status"] == "pending")
        answer = client.post(f"/api/cases/{case.id}/proposals/{waiting['id']}/answer", json={
            "approve": True, "card_version": shown["card"]["version"]})
        assert answer.status_code == status, answer.text
        if status == 403:
            assert "You approved $6M today" in answer.json()["message"]


# --- off by default, side by side ---

def test_the_planner_is_off_until_people_turn_it_on(demo, client):  # noqa: F811
    demo.go("13:30")
    sign_in(client, "treasurer")
    shown = client.get("/api/plans").json()
    assert shown["on"] is False and shown["plans"][0]["version"] is None  # a preview
    assert demo.rows(Plan) == [] and "joint" not in demo.card().inputs
    with changing() as session:
        session.add(Setting(key="account_plan", version=2, value=1, set_by="a", approved_by="b",
                            valid_from=demo.at("08:00")))
    assert client.get("/api/plans").json()["on"] is False  # never in the middle of a day
    new_demo_day()
    demo.go("13:30")
    assert client.get("/api/plans").json()["on"] is True and demo.card().inputs["joint"] is True


def test_86_every_difference_between_card_and_plan_is_listed(demo, client):  # noqa: F811
    start_clean_day(demo, (*TWO_LATE, LATER))
    demo.go("13:15")
    sign_in(client, "treasurer")
    cards, before = [demo.card(c).result for c in demo.cases("late_receipt") if "Kestrel" not in c.title], \
        len(demo.rows(Proposal))
    found = client.get("/api/plans/compare").json()
    row = next(r for r in found["accounts"] if r["account"] == "USD Custody")
    listed = {(d["payment"], d["what"]) for d in row["differences"]}
    assert ("", "Number of plans for one problem") in listed and ("PAY-3", "Shown at all") in listed
    plan = custody(client)["payments"][0]
    for what, field in (("Gap", "shortfall"), ("Advice", "advice"), ("Decide by", "decide_by"),
                        ("Careful chance of a shortfall", "chance_used")):
        different = cards[0][field] != plan[field]
        assert (("PAY-14", what) in listed) == different, (what, cards[0][field], plan[field])
    assert demo.rows(Plan) == [] and len(demo.rows(Proposal)) == before
    assert all(r["same"] == (not r["differences"]) for r in found["accounts"])


def test_0009_stops_when_a_decision_was_made_on_a_plan(desk):
    from alembic import command
    from alembic.config import Config

    from app.setup import upgrade_tables
    config = Config("alembic.ini")
    desk.demo.go("13:30")
    desk.propose(desk.cases()[0])
    try:
        with pytest.raises(RuntimeError, match="undo stopped"):
            command.downgrade(config, "0008")
        new_demo_day()
        command.downgrade(config, "0008")
        upgrade_tables()
        with session_scope() as session:
            assert session.scalar(text("SELECT count(*) FROM clem.account WHERE may_move")) == 3
    finally:
        upgrade_tables()


def test_the_bank_still_sends_the_planned_day(demo):
    """The planner reads the day. It never changes what the bank does."""
    planned = [e.label for e in demo.rows(SimEvent)]
    turn_on()
    demo.go("13:30")
    assert [e.label for e in demo.rows(SimEvent)] == planned and ACCOUNT == "CUSTODY-USD-1"
