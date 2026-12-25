"""Spec tests 64 to 71: funding that no bank record confirms, holds without a payment, and slow AI answers."""
import io
import threading
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.api.v1.agent.services import agent_jobs
from app.api.v1.simulator.services.day_plan import instruction
from app.core.config import get_settings
from app.core.database import session_scope
from app.models import AppState, Case, CaseEvent, ExpectedFlow, Investigation, Movement, Proposal, SimEvent
from app.worker.engine import change_bank_plan, changing
from tests.flows.clean_day import ACCOUNT, start_clean_day
from tests.flows.test_second_payment import FIRST, LATE, TWO_PAYMENTS, Desk, card_facts, lose_funding

ANSWER = {"reason": "The lender checked its records", "contact": "Night desk"}


def feed(*silent: str) -> None:
    with changing() as session:
        session.get(AppState, "broken_feeds").value = {"codes": list(silent)}


def silent_after_approval(demo, plan=(LATE, FIRST)) -> tuple[Desk, int]:
    """Borrow 2,000,000 is approved at 13:30. The feed stopped at 13:15, which is noticed at 13:36."""
    start_clean_day(demo, plan)
    demo.go("13:15")
    feed("NORTHGATE")
    desk = Desk(demo)
    demo.go("13:30")
    [case_id] = desk.ids()
    desk.decide(case_id)
    demo.go("13:37")
    return desk, case_id


def balance(desk: Desk) -> float:
    accounts = desk.people["treasurer"].get("/api/position").json()["accounts"]
    return next(a["balance"] for a in accounts if a["code"] == ACCOUNT)


def tell(desk: Desk, case_id: int, paid: bool, who: str = "senior", **changes):
    funding = desk.funding()[0]
    return desk.people[who].post(f"/api/cases/{case_id}/funding/{funding.id}/answer", json={
        "paid": paid, **ANSWER, **changes})


# --- 64 to 68: the feed is silent ---

def test_64_funding_that_cannot_be_seen_is_not_confirmed(demo):
    desk, case_id = silent_after_approval(demo)
    first = desk.read(case_id)
    alerts = [e for e in demo.rows(CaseEvent, CaseEvent.case_id == case_id) if e.move == "escalated"]
    assert alerts and alerts[0].at < demo.at("13:40"), "The senior is told when the feed goes silent"
    demo.go("13:55")  # the funding is overdue as well
    seen = desk.read(case_id)
    for view in (first, seen):
        assert view["proposals"][-1]["status"] == "not_confirmed"
        assert view["critical"] and view["owner"]["role"] == "senior"
        assert view["card"]["advice"] == "check_funding" and "ot confirmed" in view["card"]["headline"]
        assert (view["card"]["balance"], view["card"]["not_confirmed"]) == (12_000_000, 2_000_000)
        assert not view["can"]["propose"]
    before = desk.saved()
    assert desk.propose(case_id).status_code == 409
    assert desk.saved() == before and len(desk.funding()) == 1


def test_65_the_lender_did_not_pay(demo):
    desk, case_id = silent_after_approval(demo)
    demo.go("13:55")
    assert tell(desk, case_id, False, who="treasurer").status_code == 403
    assert tell(desk, case_id, False, contact="").status_code in (400, 422)
    assert tell(desk, case_id, False, reason="").status_code in (400, 422)
    assert tell(desk, case_id, False).is_success
    seen = desk.read(case_id)
    assert seen["proposals"][-1]["status"] == "failed"
    assert card_facts(seen["card"]) == ("EXT-2001", "borrow", 2_000_000)
    assert "Night desk" in " ".join(line["text"] for line in seen["timeline"])
    assert desk.propose(case_id, who="senior").is_success
    assert desk.approve(case_id, who="senior").status_code == 403  # still two people
    assert desk.approve(case_id).is_success
    assert [f.amount for f in desk.funding()] == [2_000_000, 2_000_000]


def test_66_the_feed_returns_with_the_bank_record(demo):
    desk, case_id = silent_after_approval(demo)
    demo.go("13:55")
    feed()
    demo.go("13:57")
    [funding] = desk.funding()
    assert funding.status == "settled" and balance(desk) == 14_000_000
    assert len(demo.rows(Movement, Movement.reference == funding.reference)) == 1
    seen = desk.read(case_id)
    assert seen["proposals"][-1]["status"] == "approved"
    assert (seen["card"]["not_confirmed"], seen["card"]["committed_funding"]) == (0, 0)


@pytest.mark.parametrize(("asked", "status"), [(True, "not_confirmed"), (False, "failed")])
def test_66_the_feed_returns_without_a_bank_record(demo, asked, status):
    """When the lender says it paid, only a bank record or a new answer ends the wait."""
    desk, case_id = silent_after_approval(demo)
    lose_funding(desk.funding()[0].reference)
    if asked:
        assert tell(desk, case_id, True).is_success
    demo.go("13:55")
    feed()
    demo.go("13:57")
    seen = desk.read(case_id)
    assert seen["proposals"][-1]["status"] == status and seen["critical"]
    assert desk.propose(case_id).is_success is not asked


def test_67_the_gap_of_another_payment_stays_open(demo):
    desk, case_id = silent_after_approval(demo, TWO_PAYMENTS)
    seen = desk.read(case_id)
    assert card_facts(seen["card"]) == ("EXT-2002", "borrow", 3_000_000)
    assert seen["card"]["not_confirmed"] == 2_000_000 and seen["critical"]
    desk.decide(case_id)
    assert [f.amount for f in desk.funding()] == [2_000_000, 3_000_000]
    first = desk.read(case_id)["payments"][0]
    assert (first["reference"], first["funding"]) == ("EXT-2001", "not_confirmed")


def test_68_the_first_loan_arrives_after_its_replacement(demo):
    desk, case_id = silent_after_approval(demo)
    assert tell(desk, case_id, False).is_success
    desk.decide(case_id)
    demo.go("13:50")
    feed()
    demo.go("13:52")
    first, second = desk.funding()
    assert balance(desk) == 16_000_000
    for loan in (first, second):
        [entry] = demo.rows(Movement, Movement.reference == loan.reference)
        assert (entry.status, loan.status) == ("matched", "settled")
    extra = [c for c in demo.cases("unusual_cash") if "extra funding" in c.title.lower()]
    assert len(extra) == 1 and "$2M" in extra[0].title and extra[0].step != "closed"
    assert desk.read(case_id)["proposals"][0]["status"] == "failed"  # the history stays
    demo.go("13:58")
    assert balance(desk) == 16_000_000


# --- 69 and 70: the request and the hold ---

def test_69_an_approval_needs_the_card_version(demo):
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    assert desk.propose(case_id).is_success
    waiting, before = desk.read(case_id, "checker")["can"]["answer"], desk.saved()
    answer = desk.people["checker"].post(f"/api/cases/{case_id}/proposals/{waiting}/answer", json={"approve": True})
    assert answer.status_code == 422 and desk.saved() == before


def _unplanned_payment(demo) -> Case:
    change_bank_plan(lambda session, now: session.add(SimEvent(
        due_at=now, kind="instruction", label="no plan", done=False, payload=instruction(
            ACCOUNT, "700000", "NO-PLAN-1", "Oakhurst Bank", now + timedelta(hours=2), False))))
    return demo.case("wrong_amount")


def test_70_one_hold_for_a_payment_that_is_not_in_the_schedule(demo):
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:00")
    case, desk = _unplanned_payment(demo), Desk(demo)
    assert desk.propose(case.id, "hold").is_success
    shown = desk.read(case.id, "checker")
    answers = [desk.approve(case.id, shown["card"]["version"], proposal=shown["can"]["answer"]).status_code
               for _ in range(2)]
    assert answers == [200, 409] and desk.propose(case.id, "hold").status_code == 409
    [made] = demo.rows(Proposal, Proposal.case_id == case.id)
    assert made.payment_id is None and made.instruction_id == case.instruction_id
    copy = text("INSERT INTO clem.proposal (case_id, instruction_id, card_version, option, amount, reason, status, "
                "proposed_by_id, proposed_at) SELECT case_id, instruction_id, card_version, option, amount, reason, "
                "status, proposed_by_id, proposed_at FROM clem.proposal WHERE id = :id")
    with pytest.raises(IntegrityError), session_scope() as session:
        session.execute(copy, {"id": made.id})


# --- 71: a slow AI provider ---

@pytest.fixture
def slow_ai(monkeypatch):
    """The real work runs, but each answer waits until the test lets it go."""
    asked, go_on, real = threading.Semaphore(0), threading.Semaphore(0), agent_jobs.investigate

    def slow(shot):
        asked.release()
        assert go_on.acquire(timeout=30)
        return real(shot)

    monkeypatch.setattr(agent_jobs, "investigate", slow)
    return asked, go_on


def test_71_a_waiting_ai_request_never_blocks_an_approval(demo, slow_ai):
    asked, go_on = slow_ai
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    assert desk.propose(case_id).is_success
    work = threading.Thread(target=agent_jobs.run_investigation, args=(case_id,))
    work.start()
    try:
        assert asked.acquire(timeout=30)
        assert desk.approve(case_id).is_success
        assert demo.rows(Investigation, Investigation.case_id == case_id) == []
    finally:
        for _ in range(3):
            go_on.release()
        work.join(30)
    assert not work.is_alive()


def test_71_an_explanation_of_old_facts_is_not_saved(demo, slow_ai):
    """The card changed while the AI was working, so it is asked again about the new card."""
    asked, go_on = slow_ai
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    work = threading.Thread(target=agent_jobs.run_investigation, args=(case_id,))
    work.start()
    try:
        assert asked.acquire(timeout=30)
        desk.decide(case_id)  # the card is now about EXT-2002
        go_on.release()
        assert asked.acquire(timeout=30), "The old answer was used"
        assert demo.rows(Investigation, Investigation.case_id == case_id) == []
    finally:
        for _ in range(3):
            go_on.release()
        work.join(30)
    assert len(demo.rows(Investigation, Investigation.case_id == case_id)) == 1


def test_only_simulated_funding_can_be_lost(demo):
    """The demo button takes away the lender's answer. Payments and receipts stay as they are."""
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    desk.decide(case_id)
    plan = {e.label for e in demo.rows(SimEvent, SimEvent.done.is_(False))}
    demo.play("lender_does_not_pay")
    left = {e.label for e in demo.rows(SimEvent, SimEvent.done.is_(False))}
    assert plan - left == {desk.funding()[0].reference}
    demo.go("13:55")
    with session_scope() as session:
        assert session.scalar(select(ExpectedFlow.status).where(ExpectedFlow.kind == "funding")) == "failed"


@pytest.mark.parametrize(("mode", "status"), [("false", 403), ("true", 200)])
def test_the_lender_button_is_there_only_in_demo_mode(demo, monkeypatch, mode, status):
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    desk.decide(case_id)
    plan = len(demo.rows(SimEvent, SimEvent.done.is_(False)))
    monkeypatch.setenv("DEMO_MODE", mode)
    get_settings.cache_clear()
    try:
        web = desk.people["treasurer"]
        view = web.get("/api/demo").json()
        assert view["can_reset"] is (mode == "true")
        assert ("lender_does_not_pay" in {b["name"] for b in view["buttons"]}) is (mode == "true")
        assert web.post("/api/demo/play/lender_does_not_pay").status_code == status
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert len(demo.rows(SimEvent, SimEvent.done.is_(False))) == plan - (mode == "true")


def test_the_report_of_a_case_that_waits_for_the_lender(demo):
    desk, case_id = silent_after_approval(demo)
    file = desk.people["treasurer"].get(f"/api/cases/{case_id}/report")
    words = " ".join(str(c.value) for sheet in load_workbook(io.BytesIO(file.content)) for row in sheet for c in row)
    assert file.status_code == 200 and "the funding is not confirmed" in words
