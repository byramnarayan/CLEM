"""P0.1 to P0.3: find the late receipt, work out the shortfall and advise."""
import pytest

from app.models import CaseEvent, ExpectedFlow, Movement


def test_late_receipt_makes_one_case_at_1315(demo):
    demo.go("13:14")
    assert demo.cases("late_receipt") == []
    demo.go("13:15").go("13:29")
    case = demo.case()
    assert case.opened_at == demo.at("13:15")
    assert case.critical and case.step == "resolving"
    assert demo.moves(case)[:2] == ["detected", "assigned"]


def test_shortfall_amount_cause_and_chance(demo):
    card = demo.go("13:30").card()
    assert card.result["shortfall"] == 3_000_000
    assert card.result["causes"] == ["KST-88210"]
    assert card.result["chance"] == pytest.approx(0.70)
    assert card.result["chance_low"] == pytest.approx(0.51, abs=0.005)
    assert card.result["chance_high"] == pytest.approx(0.83, abs=0.005)
    assert card.inputs["arrival_facts"][0]["cases"] == 20


def test_wait_first_then_borrow(demo):
    card = demo.go("13:30").card()
    assert (card.advice, card.headline) == ("wait", "Wait. Decide by 14:00")
    card = demo.go("14:00").card()
    assert (card.advice, card.headline) == ("act", "Borrow $3M")
    assert card.result["chance"] == pytest.approx(14 / 17, abs=0.001)
    assert card.decide_by == demo.at("14:00")


def test_each_option_shows_both_costs(demo):
    card = demo.go("14:00").card()
    options = {o["id"]: o for o in card.result["options"]}
    assert options["borrow"]["cost_if_needed"] == options["borrow"]["cost_if_not_needed"] == 441.67
    assert options["wait"]["cost_if_needed"] == 25_833.33
    assert options["wait"]["cost_if_not_needed"] == 0
    assert not options["own_cash"]["available"] and "spare" in options["own_cash"]["why_not"]
    assert card.result["break_even"] == pytest.approx(0.0171, abs=0.0001)


def test_small_late_charge_means_accept_the_risk(demo):
    card = demo.go("13:30").play("flexible_deadline").card()
    assert card.advice == "accept_risk"
    assert card.result["cost_of_failing"] == 500
    assert card.result["break_even"] == pytest.approx(0.8833, abs=0.001)
    assert demo.case().critical is False


def test_part_payment_is_worked_out_again(demo):
    demo.go("13:30").play("part_payment")
    card = demo.card()
    assert demo.flow("KST-88210").settled_amount == 4_000_000
    assert card.result["shortfall"] == 0 and card.advice == "no_action"
    assert len(demo.cases("late_receipt")) == 1


def test_receipt_that_lands_ends_the_case(demo):
    demo.go("13:30").play("receipt_lands").go("13:51")
    case = demo.case()
    assert case.step == "accepting" and case.confirming_event_id
    outcome = demo.outcome(case)
    assert outcome.shortfall_happened is False and outcome.actual_cost == 0
    assert float(outcome.predicted) >= 0.7
    demo.accept("treasurer", case)
    assert demo.case().step == "closed"


def test_same_bank_message_twice_is_saved_once(demo):
    from app.api.v1.facts.services.readers.message_reader import read_message
    from app.api.v1.simulator.services.messages import camt054
    from app.worker.engine import change_now
    xml = camt054("TWICE", "NOSTRO-USD-1", "USD", "in", "10", "X-1", "Aldgate Bank", demo.at("12:00"))
    events = read_message("camt.054", xml, "Meridian Bank")
    assert change_now(lambda p: p.day.save_events(events + events)) == 1
    assert change_now(lambda p: p.day.save_events(events)) == 0
    assert len(demo.rows(Movement, Movement.reference == "X-1")) == 1


def test_duplicate_credit_is_not_cash(demo):
    before = demo.go("13:30").card().inputs["balance"]
    demo.play("duplicate_credit").go("13:31")
    assert demo.card(demo.case()).inputs["balance"] == before
    assert demo.case("duplicate").movement_id
    assert demo.case("duplicate").step == "investigating"


def test_every_step_has_a_time_and_a_person(demo):
    demo.go("14:05")
    for line in demo.rows(CaseEvent):
        assert line.at and line.by and line.text


def test_a_second_payment_hit_by_the_same_receipt_gets_its_own_case(demo):
    demo.go("14:00")
    case = demo.case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    demo.go("14:35")
    demo.accept("senior" if demo.case().escalated else "treasurer", case)
    # The later receipt is cancelled, so the 16:30 payment is short because of the same missing money.
    from app.worker.engine import changing
    with changing() as session:
        flow = session.get(ExpectedFlow, demo.flow("ALD-10260").id)
        flow.status = "cancelled"
    demo.go("15:00")
    kinds = demo.cases("late_receipt")
    assert len(kinds) == 2 and demo.card(kinds[1]).result["shortfall"] == 2_000_000
