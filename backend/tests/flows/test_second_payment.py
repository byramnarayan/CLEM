"""Spec tests 1 to 10, 45, 46 and 59 to 63: one case, two payments, and never more money than the gap."""
import io
from datetime import datetime
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.api.deps import login_guard
from app.core.config import get_settings
from app.core.database import session_scope
from app.main import app
from app.models import Case, CaseEvent, DecisionCard, ExpectedFlow, Proposal, SimEvent
from app.setup import upgrade_tables
from app.worker.engine import changing
from tests.flows.clean_day import start_clean_day

LATE = ("EXT-1001", "Marlow Savings", "in", "5000000.00", "12:45", "no")
FIRST = ("EXT-2001", "Oakhurst Bank", "out", "14000000.00", "14:00", "yes")
SECOND = ("EXT-2002", "Oakhurst Bank", "out", "3000000.00", "15:00", "yes")
OTHER_LATE = ("EXT-1003", "Juniper Bank", "in", "100000.00", "12:45", "no")
TWO_PAYMENTS = (LATE, FIRST, SECOND)


class Desk:
    """Works like the screen: reads a case, then sends the card version that it showed."""

    def __init__(self, demo) -> None:
        self.demo = demo
        self.people = {}
        for name in ("treasurer", "checker", "senior"):
            login_guard._wrong.clear()
            self.people[name] = TestClient(app)
            self.people[name].post("/api/auth/login", json={"username": name, "password": "clem-demo"})

    def ids(self, start: str = "EXT-") -> list[int]:
        flows = {f.id: f.reference for f in self.demo.rows(ExpectedFlow)}
        return [c.id for c in self.demo.cases("late_receipt") if flows[c.expected_id].startswith(start)]

    def read(self, case_id: int, who: str = "treasurer") -> dict:
        return self.people[who].get(f"/api/cases/{case_id}").json()

    def propose(self, case_id: int, option: str = "borrow", version: int | None = None, who: str = "treasurer"):
        version = version or self.read(case_id)["card"]["version"]
        return self.people[who].post(f"/api/cases/{case_id}/propose", json={
            "card_version": version, "option": option, "reason": "Checked by phone"})

    def approve(self, case_id: int, version: int | None = None, who: str = "checker", proposal: int | None = None):
        version = version or self.read(case_id)["card"]["version"]
        proposal = proposal or self.read(case_id)["proposals"][-1]["id"]
        return self.people[who].post(f"/api/cases/{case_id}/proposals/{proposal}/answer", json={
            "approve": True, "card_version": version})

    def decide(self, case_id: int, option: str = "borrow") -> None:
        for answer in (self.propose(case_id, option), self.approve(case_id)):
            assert answer.is_success, answer.json()

    def funding(self) -> list[ExpectedFlow]:
        return self.demo.rows(ExpectedFlow, ExpectedFlow.kind == "funding", ExpectedFlow.direction == "in")

    def saved(self) -> tuple:
        """Everything that a refused request must leave as it was."""
        with session_scope() as session:
            return (tuple(session.execute(select(Proposal.id, Proposal.status, Proposal.decided_by_id)
                                          .order_by(Proposal.id))),
                    *(session.scalar(select(func.count(t.id))) for t in (CaseEvent, ExpectedFlow, SimEvent)))


@pytest.fixture
def desk(demo) -> Desk:
    start_clean_day(demo, TWO_PAYMENTS)
    return Desk(demo)


@pytest.fixture
def first_done(desk) -> int:
    """13:30, and Borrow 2,000,000 for EXT-2001 is approved."""
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    desk.decide(case_id)
    return case_id


def lose_funding(reference: str) -> None:
    """The lender never sends the money, so no bank record comes."""
    with changing() as session:
        for event in session.scalars(select(SimEvent).where(SimEvent.label == reference)):
            session.delete(event)


def card_facts(card: dict) -> tuple:
    return card["payment"]["reference"], card["option"], card["amount"]


# --- tests 1 to 10 ---

def test_01_the_first_payment_needs_two_million(desk):
    desk.demo.go("13:30")
    card = desk.read(desk.ids()[0])["card"]
    assert card_facts(card) == ("EXT-2001", "borrow", 2_000_000)


def test_02_two_people_decide(desk, first_done):
    [made] = desk.read(first_done)["proposals"]
    assert (made["proposed_by"]["name"], made["decided_by"]["name"]) == ("Tara Dsouza", "Chirag Patel")
    assert (made["status"], made["amount"]) == ("approved", 2_000_000)


def test_03_the_gap_of_the_second_payment(desk, first_done):
    card = desk.read(first_done)["card"]
    assert card_facts(card) == ("EXT-2002", "borrow", 3_000_000)
    assert datetime.fromisoformat(card["decide_by"]) == desk.demo.at("14:30")
    borrow = next(o for o in card["options"] if o["id"] == "borrow")
    assert borrow["cost_if_needed"] == pytest.approx(441.67, abs=0.01)
    assert card["cost_of_failing"] == pytest.approx(25_833.33, abs=0.01)


def test_03_committed_funding_is_shown_apart_from_cash(desk, first_done):
    card = desk.read(first_done)["card"]
    assert card["balance"] == 12_000_000
    assert card["committed_funding"] == 2_000_000
    desk.demo.go("13:45")  # the bank has confirmed it, so it is cash now
    card = desk.read(first_done)["card"]
    assert (card["balance"], card["committed_funding"]) == (14_000_000, 0)


def test_04_the_second_payment_can_be_proposed_and_approved(desk, first_done):
    assert desk.read(first_done)["can"]["propose"]
    desk.decide(first_done)
    assert [f.amount for f in desk.funding()] == [2_000_000, 3_000_000]


def test_05_the_case_waits_for_both_results(desk, first_done):
    desk.decide(first_done)
    desk.demo.go("14:05")
    assert desk.demo.flow("EXT-2001").status == "settled"
    refused = desk.people["senior"].post(f"/api/cases/{first_done}/accept", json={})
    assert refused.status_code == 409 and desk.read(first_done)["step"] != "closed"
    desk.demo.go("15:05")
    assert desk.demo.flow("EXT-2002").status == "settled"
    assert desk.people["senior"].post(f"/api/cases/{first_done}/accept", json={}).is_success
    assert desk.read(first_done)["step"] == "closed"


def test_06_approving_twice_makes_one_decision(desk):
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    assert desk.propose(case_id).is_success
    shown = desk.read(case_id, "checker")
    version, proposal = shown["card"]["version"], shown["can"]["answer"]
    answers = [desk.approve(case_id, version, proposal=proposal).status_code for _ in range(2)]
    assert answers == [200, 409]
    moves = [e.move for e in desk.demo.rows(CaseEvent, CaseEvent.case_id == case_id)]
    assert moves.count("approved") == 1 and len(desk.funding()) == 1


def test_07_an_outdated_card_changes_nothing(desk):
    """The advice is the same at 13:45, but its chance moved, so the checker is looking at an old card."""
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    old = desk.read(case_id)["card"]["version"]
    assert desk.propose(case_id).is_success
    desk.demo.go("13:45")
    assert desk.read(case_id)["card"]["version"] > old
    before = desk.saved()
    assert desk.approve(case_id, version=old).status_code == 409
    assert desk.saved() == before


def test_08_the_late_money_arrives_after_the_first_approval(desk, first_done):
    with changing() as session:
        session.add(SimEvent(due_at=desk.demo.at("13:40"), kind="cash", label="EXT-1001", done=False, payload={
            "account": "CUSTODY-USD-1", "direction": "in", "amount": "5000000.00", "reference": "EXT-1001",
            "party": "Marlow Savings", "unscheduled": False}))
    desk.demo.go("13:45")
    assert desk.demo.flow("EXT-1001").status == "settled"
    desk.demo.go("15:05")
    assert desk.demo.flow("EXT-2002").status == "settled"
    assert [f.amount for f in desk.funding()] == [2_000_000]


@pytest.mark.parametrize("how", ["fails", "is cancelled"])
def test_09_lost_funding_returns_to_the_gap(desk, first_done, how):
    [funding] = desk.funding()
    assert card_facts(desk.read(first_done)["card"]) == ("EXT-2002", "borrow", 3_000_000)
    lose_funding(funding.reference)
    if how == "is cancelled":
        with changing() as session:
            session.get(ExpectedFlow, funding.id).status = "cancelled"
        desk.demo.go("13:35")
    else:
        desk.demo.go("13:55")
    seen = desk.read(first_done)
    assert card_facts(seen["card"]) == ("EXT-2001", "borrow", 2_000_000)
    assert seen["card"]["committed_funding"] == 0 and seen["can"]["propose"]


def test_10_the_proposer_cannot_approve(desk):
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    assert desk.propose(case_id, who="senior").is_success
    assert desk.approve(case_id, who="senior").status_code == 403
    assert desk.funding() == []


# --- the other rules of Phase 2 ---

def test_45_an_accepted_risk_does_not_block_a_card_that_already_said_borrow(desk):
    """Only the chance moves between 13:30 and 13:45. The advice stays Borrow 2,000,000."""
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    desk.decide(case_id, "wait")
    first = desk.read(case_id)["card"]
    desk.demo.go("13:45")
    seen = desk.read(case_id)
    assert seen["card"]["version"] > first["version"]
    assert card_facts(seen["card"]) == card_facts(first) == ("EXT-2001", "borrow", 2_000_000)
    assert seen["can"]["propose"]
    desk.decide(case_id)
    assert [f.amount for f in desk.funding()] == [2_000_000]


def test_46_two_cases_cannot_fund_the_same_gap(demo):
    start_clean_day(demo, (*TWO_PAYMENTS, OTHER_LATE))
    desk = Desk(demo)
    demo.go("13:30")
    one, two = desk.ids()
    cards = {i: desk.read(i)["card"] for i in (one, two)}
    assert [card_facts(c) for c in cards.values()] == [("EXT-2001", "borrow", 2_000_000)] * 2
    assert desk.propose(one).is_success
    assert desk.propose(two).status_code == 409  # one open proposal for each payment, in all cases
    assert desk.approve(one).is_success
    assert desk.propose(two, version=cards[two]["version"]).status_code == 409
    assert [f.amount for f in desk.funding()] == [2_000_000]


def _demo_mode(monkeypatch, value: str) -> None:
    monkeypatch.setenv("DEMO_MODE", value)
    get_settings.cache_clear()


@pytest.mark.parametrize(("mode", "status"), [("false", 403), ("true", 200)])
def test_59_the_reset_needs_demo_mode(desk, first_done, monkeypatch, mode, status):
    before = desk.saved()
    _demo_mode(monkeypatch, mode)
    try:
        assert desk.people["treasurer"].post("/api/demo/reset").status_code == status
        assert (desk.saved() == before) is (mode == "false")
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_59_demo_mode_is_off_when_nobody_set_it():
    assert type(get_settings()).model_fields["demo_mode"].default is False


@pytest.mark.parametrize("change", ["UPDATE clem.proposal SET amount = 1", "DELETE FROM clem.proposal",
                                    "UPDATE clem.proposal SET status = 'rejected'"])
def test_60_an_approved_proposal_cannot_be_changed(desk, first_done, change):
    before = desk.saved()
    with pytest.raises(DBAPIError, match="approved"), session_scope() as session:
        session.execute(text(change))
    assert desk.saved() == before


@pytest.mark.parametrize("plan", [TWO_PAYMENTS, (*TWO_PAYMENTS, OTHER_LATE)], ids=["one case", "two cases"])
def test_61_repeated_tries_never_borrow_more_than_the_gap(demo, plan):
    start_clean_day(demo, plan)
    desk, seen = Desk(demo), {}
    for clock in ("13:30", "13:35", "13:45", "13:55", "14:05", "14:15"):
        demo.go(clock)
        for case_id in desk.ids():
            seen.setdefault(case_id, set()).add(desk.read(case_id)["card"]["version"])
            for version in sorted(seen[case_id]):
                for _ in range(2):
                    desk.propose(case_id, version=version)
                if desk.read(case_id)["proposals"]:
                    for _ in range(2):
                        desk.approve(case_id, version=version)
            seen[case_id].add(desk.read(case_id)["card"]["version"])
        assert sum(f.amount for f in desk.funding()) <= 5_000_000
    demo.go("15:05")
    assert sum(f.amount for f in desk.funding()) == 5_000_000
    assert [demo.flow(r).status for r in ("EXT-2001", "EXT-2002")] == ["settled", "settled"]


def _second_becomes_short(demo) -> None:
    """A receipt that covered the second payment is called off."""
    with changing() as session:
        flow = session.scalar(select(ExpectedFlow).where(ExpectedFlow.reference == "EXT-1002"))
        flow.status = "cancelled"


def _covered_second(demo) -> tuple[Desk, int]:
    """The second payment is safe at first, because EXT-1002 is due before it."""
    cover = ("EXT-1002", "Fenwick Trust", "in", "3000000.00", "14:45", "no")
    start_clean_day(demo, (*TWO_PAYMENTS, cover))
    desk = Desk(demo)
    demo.go("13:30")
    [case_id] = desk.ids()
    desk.decide(case_id)
    demo.go("14:05")
    assert demo.flow("EXT-2001").status == "settled"
    return desk, case_id


def test_62_short_after_the_first_case_closes(demo):
    desk, first = _covered_second(demo)
    assert desk.people["senior"].post(f"/api/cases/{first}/accept", json={}).is_success
    _second_becomes_short(demo)
    demo.go("14:10")
    [again, second] = desk.ids()
    assert again == first and card_facts(desk.read(second)["card"]) == ("EXT-2002", "borrow", 3_000_000)
    desk.decide(second)
    demo.go("15:05")
    assert demo.flow("EXT-2002").status == "settled"
    assert sum(f.amount for f in desk.funding()) == 5_000_000


def test_62_short_while_the_first_case_still_waits_to_be_closed(demo):
    """The first payment is paid, but nobody closed the case yet. The new gap must not stay hidden."""
    desk, first = _covered_second(demo)
    _second_becomes_short(demo)
    demo.go("14:10")
    assert desk.ids() == [first]
    seen = desk.read(first)
    assert card_facts(seen["card"]) == ("EXT-2002", "borrow", 3_000_000) and seen["can"]["propose"]
    assert desk.people["senior"].post(f"/api/cases/{first}/accept", json={}).status_code == 409
    desk.decide(first)
    demo.go("15:05")
    assert demo.flow("EXT-2002").status == "settled"


def test_63_a_refusal_brings_the_current_card(desk):
    desk.demo.go("13:30")
    [case_id] = desk.ids()
    old = desk.read(case_id)["card"]["version"]
    desk.decide(case_id)
    refused = desk.propose(case_id, version=old)
    assert refused.status_code == 409
    answer, now = refused.json(), desk.read(case_id)["card"]
    assert answer["message"] and answer["card"] == now
    assert answer["card"]["version"] == now["version"] > old
    assert answer["remaining_gap"] == 3_000_000


def test_repeated_requests_make_no_more_cards(demo):
    """Two receipts are due at the same minute, so their order must not change by itself."""
    start_clean_day(demo, (*TWO_PAYMENTS, OTHER_LATE))
    demo.go("13:30")
    desk = Desk(demo)
    one, _ = desk.ids()
    cards = len(demo.rows(DecisionCard))
    for _ in range(4):
        assert desk.propose(one, version=1).status_code == 409
    assert len(demo.rows(DecisionCard)) == cards


# --- links, the database rules, the screen and the report ---

def test_every_proposal_names_its_payment(desk, first_done):
    desk.decide(first_done)
    paid = {f.id: f.reference for f in desk.demo.rows(ExpectedFlow)}
    assert [(p.case_id, paid[p.payment_id]) for p in desk.demo.rows(Proposal)] == [
        (first_done, "EXT-2001"), (first_done, "EXT-2002")]


@pytest.mark.parametrize(("status", "same_case"), [("pending", True), ("pending", False), ("approved", True)])
def test_the_database_itself_refuses_a_second_one(demo, status, same_case):
    """One open proposal for each case, one for each payment, and one live decision for each card."""
    start_clean_day(demo, (*TWO_PAYMENTS, OTHER_LATE))
    demo.go("13:30")
    one, two = Desk(demo).ids()
    payment = demo.flow("EXT-2001").id
    add = text("INSERT INTO clem.proposal (case_id, payment_id, card_version, option, amount, reason, status, "
               "proposed_by_id, proposed_at) VALUES (:case, :payment, 1, 'borrow', 1, '', :status, 1, now())")
    with session_scope() as session:
        session.execute(add, {"case": one, "payment": payment, "status": status})
    with pytest.raises(IntegrityError), session_scope() as session:
        session.execute(add, {"case": one if same_case else two, "payment": payment, "status": status})


@pytest.mark.parametrize("status", ["rejected", "stale"])
def test_finished_proposals_never_block(demo, status):
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    desk = Desk(demo)
    [case_id] = desk.ids()
    with session_scope() as session:
        for _ in range(2):
            session.add(Proposal(case_id=case_id, payment_id=demo.flow("EXT-2001").id, card_version=1, option="borrow",
                                 amount=Decimal(1), reason="", status=status, proposed_by_id=1,
                                 proposed_at=demo.at("13:30")))
    assert desk.propose(case_id).is_success


def test_the_case_screen_and_the_report_list_each_payment(desk, first_done):
    desk.decide(first_done)
    desk.demo.go("15:05")
    rows = desk.read(first_done)["payments"]
    assert [(r["reference"], r["amount"], r["proposed_by"], r["approved_by"], r["result"]) for r in rows] == [
        ("EXT-2001", 14_000_000, "Tara Dsouza", "Chirag Patel", "settled"),
        ("EXT-2002", 3_000_000, "Tara Dsouza", "Chirag Patel", "settled")]
    assert [r["decision"] for r in rows] == ["Borrow $2M", "Borrow $3M"]
    file = desk.people["treasurer"].get(f"/api/cases/{first_done}/report")
    words = [c.value for sheet in load_workbook(io.BytesIO(file.content)) for row in sheet for c in row]
    assert "Payments in this case" in words and {"EXT-2001", "EXT-2002"} <= set(words)


# --- migration 0006 ---

def test_0006_links_old_proposals_from_their_saved_cards(desk, first_done):
    """Undo, then apply again. The links must come back from the cards alone."""
    before = [(p.id, p.payment_id) for p in desk.demo.rows(Proposal)]
    config = Config("alembic.ini")
    try:
        command.downgrade(config, "0005")
    finally:
        upgrade_tables()
    assert [(p.id, p.payment_id) for p in desk.demo.rows(Proposal)] == before
    assert desk.demo.rows(Case)
