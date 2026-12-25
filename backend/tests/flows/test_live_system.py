"""Phase 8, part B: a live system with the real clock. Tests 116 to 124."""
import time
from datetime import date

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import session_scope
from app.models import CaseEvent, DecisionCard, ExpectedFlow, SimEvent, UnscheduledDay
from app.reference_cache import reference_cache
from app.setup import prepare, upgrade_tables
from app.worker.engine import changing, look_now, move_clock
from tests.flows.conftest import seed_reference
from tests.flows.live_system import ACCOUNT, SECOND, Live, M


@pytest.fixture
def live(monkeypatch):
    yield Live(monkeypatch)


@pytest.fixture(scope="module", autouse=True)
def demo_again():
    """The other tests share one demo database, so it is made new after this file."""
    yield
    with session_scope() as session:
        session.execute(text("DROP SCHEMA IF EXISTS clem CASCADE"))
    reference_cache.clear()
    upgrade_tables()
    with changing() as session:
        seed_reference(session)


# 116
def test_a_live_system_starts_empty_and_never_becomes_a_demo(live, monkeypatch):
    assert live.get("/position")["accounts"] == [] and live.get("/cases")["cases"] == []
    assert live.get("/days")["live"] and live.get("/auth/me")["live"]
    for path in ("jump", "reset", "run", "play/late_receipt"):
        assert live.post(f"/demo/{path}", {"to": "14:00", "running": True, "speed": 1}, "sven").status_code == 403, path
    with pytest.raises(Exception, match="live"):
        move_clock(minutes_more=5)
    for statement in ("TRUNCATE clem.event CASCADE", "TRUNCATE clem.app_state", "TRUNCATE clem.system_kind",
                      "UPDATE clem.system_kind SET kind = 'demo'", "DELETE FROM clem.system_kind"):
        with pytest.raises(Exception, match="never emptied|only be added"), session_scope() as session:
            session.execute(text(statement))
    monkeypatch.setattr(get_settings(), "clem_kind", "demo")
    with pytest.raises(SystemExit, match="belongs to a live system"):
        prepare()


@pytest.mark.parametrize(("name", "value"), [("demo_mode", True), ("cookie_secure", False), ("session_secret", "x")])
def test_a_live_system_refuses_settings_of_a_demo(live, monkeypatch, name, value):
    monkeypatch.setattr(get_settings(), name, value)
    with pytest.raises(SystemExit, match=name.upper()):
        prepare()


# 117
def test_the_closing_balance_opens_the_next_day_and_an_open_receipt_goes_on(live):
    live.account()
    live.plan("REC-1", "in", 2 * M, "11:00")
    live.plan("PAY-1", "out", 3 * M, "15:00")
    live.at("11:30")
    late = live.cases("late_receipt")
    assert len(late) == 1
    live.statement("S1", live.day, live.entry("PAY-1", 3 * M, "out", at="11:20"), opening=10 * M, closing=7 * M)
    assert live.position()["balance"] == 7 * M
    live.at("2027-03-02 00:01")
    first, second = live.days()
    assert (first.closing, second.opening, second.day) == (7 * M, 7 * M, date(2027, 3, 2))
    flow = live.rows(ExpectedFlow, ExpectedFlow.reference == "REC-1")[0]
    assert flow.status == "open" and flow.carried_from == date(2027, 3, 1)
    case = live.cases("late_receipt")
    assert len(case) == 1 and case[0].id == late[0].id and case[0].step != "closed"
    shown = live.position()
    assert shown["balance"] == 7 * M and shown["opening"]["state"] == "confirmed"
    assert [f["reference"] for f in shown["flows"]] == ["REC-1"]
    live.at("2027-03-02 10:00")
    live.statement("S2", live.day, live.entry("REC-1", 2 * M, at="09:55"), opening=7 * M, closing=9 * M)
    assert live.position()["balance"] == 9 * M
    assert live.cases("late_receipt")[0].step == "accepting"
    with pytest.raises(Exception, match="closed day"), session_scope() as session:
        session.execute(text("UPDATE clem.account_day SET closing = 1 WHERE closing IS NOT NULL"))
    live.checks_pass()


def test_money_under_review_stays_under_review_and_counts_once_when_a_person_accepts_it(live):
    live.account()
    live.statement("S1", live.day, live.entry("ODD-1", M, at="08:30"), opening=10 * M, closing=11 * M)
    assert live.position()["figures"]["under_review"] == M
    live.at("2027-03-03 09:00")
    shown = live.position()
    assert (shown["figures"]["usable"], shown["figures"]["bank_balance"]) == (10 * M, 11 * M)
    case = live.cases("unusual_cash")[0]
    said = live.post(f"/cases/{case.id}/dismiss", {"reason_code": "real_money", "reason": "It is ours"}, "sven")
    assert said.is_success, said.text
    assert live.position()["figures"]["usable"] == 11 * M
    live.at("2027-03-04 09:00")
    assert live.position()["figures"] | {"committed": 0} == {
        "usable": 11 * M, "bank_balance": 11 * M, "under_review": 0, "held_debits": 0, "committed": 0}
    live.checks_pass()


# 118
def test_every_account_changes_its_day_by_its_own_calendar(live):
    live.account(calendar="US")
    with session_scope() as session:
        row = session.execute(text("SELECT time_zone, closes FROM clem.calendar WHERE code = 'US'")).one()
    assert row.time_zone == "America/New_York"
    live.at("2027-03-02 00:30")  # 14:00 in New York
    assert len(live.days()) == 1
    live.at("2027-03-02 11:00")  # after midnight in New York
    assert [d.day for d in live.days()] == [date(2027, 3, 1), date(2027, 3, 2)]
    live.at("2027-03-07 12:00")  # a Sunday there and here
    assert live.days()[-1].day == date(2027, 3, 8)


# 119
def test_a_statement_that_comes_the_next_morning_counts_and_confirms(live):
    live.account()
    live.plan("REC-1", "in", 2 * M, "15:00")
    yesterday = live.day
    live.at("2027-03-02 08:30")
    assert live.position()["opening"]["state"] == "worked_out"
    live.statement("S1", yesterday, live.entry("REC-1", 2 * M, day=yesterday, at="14:50"), opening=10 * M,
                   closing=12 * M)
    shown = live.position()
    assert shown["balance"] == 12 * M and shown["opening"]["state"] == "confirmed"
    assert live.rows(ExpectedFlow)[0].status == "settled" and live.cases("opening_differs") == []
    live.checks_pass()


def test_when_the_bank_has_another_balance_the_senior_decides(live):
    live.account()
    live.account(SECOND, 30 * M)
    yesterday = live.day
    live.at("2027-03-02 08:30")
    live.statement("S1", yesterday, opening=9 * M, closing=9 * M)
    shown = live.position()
    assert shown["balance"] == 10 * M and shown["opening"]["state"] == "differs"  # never corrected by itself
    case = live.cases("opening_differs")[0]
    detail = live.get(f"/cases/{case.id}", "sven")
    assert detail["opening_difference"]["difference"] == -M and detail["can"]["answer_difference"]
    assert detail["owner"]["role"] == "senior"
    live.plan("PAY-1", "out", 20 * M, "15:00", fixed_deadline="yes")
    live.at("2027-03-03 08:30")  # nobody answered, so the question goes on
    assert len(live.cases("opening_differs")) == 1 and live.position()["opening"]["bank_figure"] == 9 * M
    body = {"answer": "bank", "reason": "The bank booked a fee"}
    assert live.post(f"/cases/{case.id}/opening-difference", body, "anna").status_code == 403
    assert live.post(f"/cases/{case.id}/opening-difference", body, "sven").is_success
    assert live.post(f"/cases/{case.id}/opening-difference", body, "sven").status_code == 409
    row = live.days()[-1]
    assert live.position()["balance"] == 9 * M and (row.correction, row.state) == (-M, "corrected")
    live.checks_pass()


def test_an_account_whose_balance_differs_is_no_source_and_never_says_wait(live):
    live.account()
    live.account(SECOND, 30 * M)
    yesterday = live.day
    live.at("2027-03-02 08:30")
    live.statement("S1", yesterday, opening=30 * M, closing=29 * M, account=SECOND)  # it fails by itself
    live.statement("S2", yesterday, opening=29 * M, closing=29 * M, account=SECOND)
    live.plan("REC-1", "in", 12 * M, "09:00")
    live.plan("PAY-1", "out", 20 * M, "15:00", fixed_deadline="yes")
    live.at("10:00")
    card = live.rows(DecisionCard)[-1]
    assert card.inputs["sources"] == []


# 120
def test_a_plan_can_hold_later_days_and_each_payment_joins_on_its_day(live):
    live.account()
    live.plan("PAY-9", "out", M, "15:00", day="2027-03-03")
    assert live.position()["flows"] == []
    answer = live.plan("PAY-9", "out", 2 * M, "16:00", day="2027-03-02")
    assert answer["problem_count"] == 1
    live.at("2027-03-03 09:00")
    assert [f["reference"] for f in live.position()["flows"]] == ["PAY-9"]


# 121
def test_after_a_week_off_every_day_is_there_and_clocks_are_found_late(live):
    live.account()
    live.plan("REC-1", "in", 2 * M, "09:30")
    live.at("09:50")
    assert live.cases("late_receipt")
    started = time.monotonic()
    live.at("2027-03-08 09:50")
    assert time.monotonic() - started < 120
    assert [d.day.day for d in live.days()] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert live.get("/days")["off"]["from"] < live.get("/days")["off"]["to"]
    texts = [e.text for e in live.rows(CaseEvent) if e.move == "escalated"]
    assert texts and all("Found late, because CLEM was off" in t for t in texts)
    live.at("2027-03-08 09:51")
    assert len(live.days()) == 8


# 122
def test_an_earlier_day_can_be_read_and_its_cards_give_the_same_answer(live):
    live.account()
    live.plan("REC-1", "in", 12 * M, "09:30")
    live.plan("PAY-1", "out", 20 * M, "15:00", fixed_deadline="yes")
    live.at("10:00")
    case, day = live.cases("late_receipt")[0], live.day
    live.at("2027-03-04 10:00")
    old = live.get(f"/position/{day}")["accounts"][0]
    assert (old["opening"], old["closing"]) == (10 * M, 10 * M) and len(old["flows"]) == 2
    assert [c["id"] for c in live.get("/cases", day=day)["cases"]] == [case.id]
    assert live.get(f"/cases/{case.id}/cards/1/check")["same"] is True
    assert [c["id"] for c in live.get("/value", day=day)["cases"]] == [case.id]
    assert live.get("/value")["cases"] == []
    assert live.web("anna").get("/api/position/2027-04-01").status_code == 400


# 123
def test_only_a_bank_record_makes_a_loan_cash(live):
    live.account()
    live.plan("REC-1", "in", 12 * M, "09:15")
    live.plan("PAY-1", "out", 20 * M, "15:00", fixed_deadline="yes")
    live.at("09:35")
    case = live.cases("late_receipt")[0]
    path = f"/cases/{case.id}"
    card = live.get(path, "tara")["card"]
    said = live.post(f"{path}/propose", {"card_version": card["version"], "option": "borrow", "reason": "Now"}, "tara")
    assert said.is_success, said.text
    shown = live.get(path, "sven")
    said = live.post(f"{path}/proposals/{shown['can']['answer']}/answer",
                     {"approve": True, "card_version": shown["card"]["version"], "reason": "Yes"}, "sven")
    assert said.is_success, said.text
    assert live.rows(SimEvent) == [] and live.position()["balance"] == 10 * M
    live.at("10:30")
    funding = live.rows(ExpectedFlow, ExpectedFlow.kind == "funding")
    assert funding[0].status == "failed" and live.position()["balance"] == 10 * M
    assert live.get(path)["owner"]["role"] == "senior"
    live.at("2027-03-02 09:00")  # a new loan on the next day needs a new number
    live.plan("PAY-2", "out", M, "15:00", fixed_deadline="yes")
    card = live.get(path, "tara")["card"]
    live.post(f"{path}/propose", {"card_version": card["version"], "option": "borrow", "reason": "Again"}, "tara")
    shown = live.get(path, "sven")
    assert live.post(f"{path}/proposals/{shown['can']['answer']}/answer",
                     {"approve": True, "card_version": shown["card"]["version"], "reason": "Yes"}, "sven").is_success
    assert [f.reference for f in live.rows(ExpectedFlow, ExpectedFlow.kind == "funding")] == [
        f"CLEM-{case.id}-FUND-1", f"CLEM-{case.id}-FUND-2"]


def test_an_account_says_when_its_file_is_late(live):
    live.account(file_due_by="09:30")
    assert live.position()["file"] | {"last": None} == {"last": None, "due_by": "09:30", "late": False, "today": False}
    live.at("09:31")
    assert live.position()["file"]["late"]
    live.statement("S1", live.day, live.entry("X-1", M, "out", at="09:00"), opening=10 * M, closing=9 * M)
    assert not live.position()["file"]["late"] and live.position()["file"]["today"]


# 124
def test_only_one_clem_moves_the_day_and_another_one_takes_over(live):
    live.at("09:01")
    assert look_now("one") is False  # "test" looked first
    live.at("09:02")
    assert look_now("one") is False
    live.at("09:20", look=False)
    assert look_now("one") is True and look_now("test") is False


def test_unplanned_cash_of_a_day_becomes_real_history_only_when_the_day_is_complete(live):
    live.account()
    first = live.day
    live.statement("S1", first, live.entry("FEE-1", 5_000, "out", at="08:40"), opening=10 * M, closing=10 * M - 5_000)
    live.at("2027-03-02 09:00")
    saved = live.rows(UnscheduledDay)
    assert len(saved) == 1 and saved[0].source == "observed" and saved[0].slots[1] == -5_000
    live.load("bank_movements", {"bank_reference": "B1", "reference": "R1", "account": ACCOUNT, "direction": "sideways",
                                 "amount": "1", "currency": "USD", "date": live.day, "time": "08:00"},
              {"bank_reference": "B2", "reference": "R2", "account": ACCOUNT, "direction": "out",
               "amount": "100", "currency": "USD", "date": live.day, "time": "08:00"})
    live.at("2027-03-03 09:00")
    assert len(live.rows(UnscheduledDay)) == 1  # a row still waits in quarantine


def test_the_opening_balance_of_an_account_is_not_typed_again(live):
    live.account()
    live.at("2027-03-02 09:00")
    live.load("accounts", {"code": ACCOUNT, "name": "Ops-1", "bank": "Kestrel Bank", "currency": "USD",
                           "opening_balance": 5, "opening_balance_date": live.day, "calendar": "IN"})
    waiting = [c["id"] for c in live.get("/settings/reference", "sven")["changes"] if c["status"] == "pending"]
    said = live.post("/settings/reference/answer", {"ids": waiting, "approve": True, "reason": ""}, "sven")
    assert said.json()["code"] == "live_balance", said.text
    assert live.position()["balance"] == 10 * M
