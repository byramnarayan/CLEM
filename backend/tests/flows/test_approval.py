"""P0.4 and P0.7: two people, stale advice, bank confirmation, and saved results."""
import pytest
from sqlalchemy.exc import DBAPIError

from app.api.v1.decision.services.advice_rules import decide
from app.core.database import session_scope
from app.core.errors import ClemError, Conflict, NotAllowed
from app.models import DecisionCard, Event, Proposal


def test_borrow_from_start_to_finish(demo):
    demo.go("14:00")
    case = demo.case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    funding = demo.flow("CLEM-1-FUND-1")
    assert (funding.kind, funding.amount, funding.due_at) == ("funding", 3_000_000, demo.at("14:10"))
    assert demo.card(case).advice == "no_action"  # approved funding is counted, once
    demo.go("14:15")
    assert demo.flow("CLEM-1-FUND-1").status == "settled"
    demo.go("14:31")
    assert demo.flow("CLR-4471").status == "settled"
    case = demo.case()
    assert case.step == "accepting" and not case.escalated
    assert float(demo.outcome(case).actual_cost) == pytest.approx(441.67, abs=0.01)
    assert demo.outcome(case).shortfall_happened is True
    demo.accept("treasurer", case)
    assert demo.case().step == "closed"


def test_the_same_person_can_never_approve(demo):
    case = demo.go("14:00").case()
    demo.propose("senior", case, "borrow")
    with pytest.raises(NotAllowed, match="another person"):
        demo.answer("senior", case)
    with pytest.raises(DBAPIError, match="proposal_two_people"), session_scope() as session:
        row = session.get(Proposal, 1)
        row.decided_by_id = row.proposed_by_id


def test_roles_are_checked(demo):
    case = demo.go("14:00").case()
    with pytest.raises(NotAllowed):
        demo.propose("analyst", case, "borrow")
    demo.propose("treasurer", case, "borrow")
    with pytest.raises(NotAllowed):
        demo.answer("analyst", case)


def test_old_advice_cannot_be_approved(demo):
    case = demo.go("13:50").case()
    demo.propose("treasurer", case, "borrow")
    demo.go("14:00")  # the advice changes from wait to borrow
    with pytest.raises(Conflict, match="changed"):
        demo.answer("checker", case)
    assert demo.rows(Proposal)[0].status == "stale"
    with pytest.raises(Conflict, match="new card"):
        demo.propose("treasurer", case, "borrow", version=1)


def test_a_new_amount_makes_the_proposal_old(demo):
    case = demo.go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    demo.play("part_payment")
    assert demo.rows(Proposal)[0].status == "stale"


def test_rejection_needs_a_reason_and_goes_back(demo):
    case = demo.go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    with pytest.raises(ClemError, match="reason"):
        demo.answer("checker", case, approve=False)
    demo.answer("checker", case, approve=False, reason="Ask Kestrel first")
    assert demo.rows(Proposal)[0].decision_reason == "Ask Kestrel first"
    demo.propose("treasurer", case, "borrow", reason="Asked. No answer.")


def test_large_amounts_need_the_senior(demo):
    from decimal import Decimal

    from app.api.v1.cases.services.settings_actions import answer_change, ask_change
    from app.worker.engine import changing
    with changing() as session:
        change = ask_change(session, demo.users["treasurer"], "approval_limit", Decimal(1_000_000), "tighter")
        with pytest.raises(NotAllowed):
            answer_change(session, demo.users["treasurer"], change.id, True, "x")
        answer_change(session, demo.users["senior"], change.id, True, "Tara")
    case = demo.go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    with pytest.raises(NotAllowed, match="senior"):
        demo.answer("checker", case)
    demo.answer("senior", case)


def test_not_following_the_advice_needs_a_reason(demo):
    case = demo.go("14:00").case()
    with pytest.raises(ClemError, match="reason"):
        demo.propose("treasurer", case, "wait")


def test_case_cannot_close_before_the_bank_confirms(demo):
    case = demo.go("14:00").case()
    with pytest.raises(Conflict, match="bank record"):
        demo.accept("treasurer", case)


def test_every_card_can_be_rebuilt(demo):
    demo.go("13:30").play("break_feed").go("14:20").play("restore_feed").play("wrong_amount").go("14:50")
    cards = demo.rows(DecisionCard)
    assert len(cards) > 5
    for card in cards:
        assert decide(card.inputs) == card.result


@pytest.mark.parametrize("table", ["event", "decision_card", "case_event", "forecast"])
def test_records_cannot_be_changed(demo, table):
    from sqlalchemy import text
    demo.go("13:30")
    for change in (f"UPDATE clem.{table} SET id = id", f"DELETE FROM clem.{table}"):
        with pytest.raises(DBAPIError, match="only be added"), session_scope() as session:
            session.execute(text(change))


def test_funding_that_never_arrives_sends_the_case_back(demo):
    from app.models import SimEvent
    from app.worker.engine import changing
    case = demo.go("13:45").case()
    demo.propose("treasurer", case, "borrow", reason="Early is safer")
    demo.answer("checker", case)
    with changing() as session:
        for event in session.query(SimEvent).filter(SimEvent.label == "CLEM-1-FUND-1"):
            session.delete(event)
    demo.go("14:10")
    case = demo.case()
    assert case.step == "resolving"
    assert demo.card(case).result["shortfall"] == 3_000_000
    demo.propose("treasurer", case, "borrow")


def test_unneeded_borrowing_is_recorded_honestly(demo):
    case = demo.go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    demo.play("receipt_lands").go("14:15")
    outcome = demo.outcome(case)
    assert outcome.shortfall_happened is False and outcome.actual_cost > 400
    assert "not needed" in outcome.note


def test_failed_payment_points_to_the_bank_record(demo):
    demo.go("14:50")
    case = demo.case()
    event = demo.rows(Event, Event.id == case.confirming_event_id)[0]
    assert event.type == "payment_failed"
    assert demo.moves(case).count("confirmed") == 0
    assert float(demo.outcome(case).actual_cost) == pytest.approx(25_833.33, abs=0.01)
