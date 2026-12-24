"""P1: wrong amounts, many late receipts, unusual cash, weak matches."""
from app.models import Match


def test_wrong_amount_is_held_before_release(demo):
    demo.go("13:00").play("wrong_amount")
    case = demo.case("wrong_amount")
    card = demo.card(case)
    assert card.advice == "hold"
    assert "$7.8M" in card.result["notes"][0] and "$900M" in card.result["notes"][0]
    demo.propose("treasurer", case, "hold")
    demo.answer("checker", case)
    demo.go("13:12")
    case = demo.case("wrong_amount")
    assert case.step == "accepting" and case.confirming_event_id
    demo.accept("treasurer", case)
    demo.go("16:01")
    assert demo.flow("INT-2207").settled_amount == 7_800_000


def test_wrong_amount_is_not_paid_while_nobody_answers(demo):
    demo.go("13:00").play("wrong_amount").go("16:20")
    assert demo.flow("INT-2207").status == "open"
    assert demo.case("wrong_amount").escalated


def test_correct_amount_makes_no_case(demo):
    demo.go("14:46")
    assert demo.cases("wrong_amount") == []


def test_many_late_receipts_switch_history_off(demo):
    demo.go("13:30")
    assert demo.card().inputs["many_late"] is False
    demo.play("many_late")
    hero = demo.cases("late_receipt")[0]
    card = demo.card(hero)
    assert card.inputs["many_late"] is True and card.result["chance"] == 1.0
    assert any("Many receipts are late" in note for note in card.result["notes"])


def test_unusual_cash_makes_a_case_only_when_a_payment_could_be_hit(demo):
    demo.go("13:05").play("unusual_cash").go("13:31")
    case = demo.case("unusual_cash")
    assert "Operations" in case.title and case.account_id
    demo.go("15:01")


def test_unusual_cash_with_no_payment_left_is_ignored(demo):
    demo.go("15:35").play("unusual_cash").go("16:31")
    assert demo.cases("unusual_cash") == []


def _credit(demo, reference: str, amount: str) -> None:
    from app.api.v1.simulator.services.demo_buttons import _add_cash
    from app.worker.engine import change_bank_plan
    change_bank_plan(lambda session, now: _add_cash(
        session, now, "manual", account="NOSTRO-USD-1", direction="in", amount=amount,
        reference=reference, party="Kestrel Bank"))


def test_weak_match_counts_only_after_a_person_agrees(demo):
    from app.api.v1.cases.services.review import answer_match
    from app.worker.engine import change_now
    demo.go("13:30")
    _credit(demo, "UNKNOWN-1", "6000000")
    match = demo.rows(Match, Match.status == "suggested")[0]
    assert demo.card().result["shortfall"] == 3_000_000
    change_now(lambda p: answer_match(p, demo.users["analyst"], match.id, True))
    assert demo.flow("KST-88210").status == "settled"
    assert demo.case().step == "accepting"


def test_rejected_match_becomes_unexpected_cash(demo):
    from app.api.v1.cases.services.review import answer_match
    from app.worker.engine import change_now
    demo.go("13:30")
    _credit(demo, "UNKNOWN-2", "6000000")
    match = demo.rows(Match, Match.status == "suggested")[0]
    change_now(lambda p: answer_match(p, demo.users["analyst"], match.id, False))
    assert demo.case("unusual_cash").title.startswith("$6M")
    assert demo.card(demo.case()).result["shortfall"] == 3_000_000


def test_whole_day_runs_to_the_end(demo):
    demo.go("18:30")
    assert demo.flow("SUP-7715").status in ("settled", "failed")
