"""P0.5 and P0.6: nobody forgets a case, and silence is never read as good news."""
from app.models import CaseEvent, Movement


def test_reminder_then_the_senior_takes_over(demo):
    demo.go("13:51")
    case = demo.case()
    assert "reminder" in demo.moves(case) and not case.escalated
    demo.go("14:01")
    case = demo.case()
    assert case.escalated and case.owner_id == demo.users["senior"].id
    assert demo.rows(Movement, Movement.reference.startswith("CLEM-")) == []  # CLEM never acts by itself


def test_no_answer_to_a_proposal_also_escalates(demo):
    case = demo.go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    demo.go("14:11")
    assert demo.case().escalated


def test_silent_feed_never_says_wait(demo):
    demo.go("13:20")
    assert demo.card().advice == "wait"
    demo.play("break_feed").go("13:36")
    card = demo.card()
    assert card.advice == "act"
    assert any("cannot see arrivals" in note for note in card.result["notes"])
    feed_case = demo.case("feed_silent")
    assert feed_case.owner_id == demo.users["dataowner"].id


def test_missed_messages_are_read_in_order(demo):
    demo.go("13:20").play("break_feed").play("receipt_lands").go("13:55")
    assert demo.flow("KST-88210").status == "open"
    demo.play("restore_feed")
    assert demo.flow("KST-88210").status == "settled"
    assert demo.flow("KST-88210").settled_at == demo.at("13:50")
    assert demo.case("feed_silent").step == "accepting"
    assert demo.case().step == "accepting"
    demo.accept("dataowner", demo.case("feed_silent"))


def test_a_quiet_day_has_no_cases(demo):
    demo.play("receipt_lands").go("13:10")
    assert demo.rows(CaseEvent) == []
