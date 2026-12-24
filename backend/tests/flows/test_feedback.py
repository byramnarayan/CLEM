"""P1.7 and P1.8: corrections are kept, help the next similar case, and train a tested model."""
import pytest

from app.api.v1.cases.services.case_view import case_detail
from app.api.v1.cases.services.feedback import review_mark
from app.api.v1.estimates.learning.services import reviews as service
from app.api.v1.estimates.learning.services.limit_suggestions import answer_suggestion
from app.api.v1.simulator.services.practice_feedback import add_practice_feedback
from app.core.errors import ClemError
from app.models import Counterparty, Feedback, FeedbackResult, LimitSuggestion, ModelVersion
from app.setup import new_demo_day
from app.worker.engine import change_now, changing


def _mark(demo, case, critical, code="usually_arrives", text="Kestrel always pays on Fridays"):
    change_now(lambda p: review_mark(p.day, demo.users["treasurer"], case.id, critical, code, text))


def test_a_correction_needs_a_reason_and_stays(demo):
    case = demo.go("13:30").case()
    with pytest.raises(ClemError, match="reason"):
        _mark(demo, case, False, text="")
    _mark(demo, case, False)
    demo.go("13:45")
    case = demo.case()
    assert case.critical is False and case.critical_by == "person"
    saved = demo.rows(Feedback)[0]
    assert (saved.old_value, saved.new_value, saved.user_name) == ("critical", "not critical", "Tara Dsouza")
    assert saved.context["rule_mark"] is True and saved.features["hard_deadline"] == 1


def test_wrong_feedback_is_not_used_for_training(demo):
    _mark(demo, demo.go("13:30").case(), False)
    demo.go("14:35")  # nobody acted, and the payment failed
    assert demo.rows(FeedbackResult)[0].supported is False
    with changing() as session:
        assert service.examples(session) == []


def test_one_correction_helps_the_next_similar_case(demo):
    demo.play("flexible_deadline").go("13:30")
    _mark(demo, demo.case(), True, "client_impact", "This client is very important")
    new_demo_day()  # feedback is kept
    demo.play("flexible_deadline").go("13:30")
    # The same receipt has the same key, so look at it as a new case.
    from app.api.v1.estimates.learning.services.similar_cases import similar_correction
    case = demo.case()
    case.key = "late:other"
    with changing() as session:
        party_id = demo.flow("KST-88210").counterparty_id
        assert similar_correction(session, case, party_id).reason_text == "This client is very important"


def test_train_approve_and_roll_back(demo):
    owner = demo.users["modelowner"]
    with changing() as session:
        with pytest.raises(ClemError, match="needs 30"):
            service.train(session, owner)
        assert add_practice_feedback(session) == 120
        made = service.train(session, owner)
        assert made.status == "candidate"
        assert made.metrics["new"]["missed_critical"] <= made.metrics["old"]["missed_critical"]
        assert made.metrics["new"]["corrections"] < made.metrics["old"]["corrections"]
        service.approve(session, owner, made.id)
    demo.play("flexible_deadline").go("13:30")
    case = demo.case()
    assert case.critical and case.critical_by == "model"  # the fixed rule alone says "not critical"
    assert "Learned" in case_detail(case.id, owner)["why_marked"]
    with changing() as session:
        service.roll_back(session, owner)
    demo.go("13:45")
    assert demo.case().critical is False
    assert demo.rows(ModelVersion)[0].status == "rolled_back"


def test_three_false_alarms_suggest_a_longer_wait(demo):
    for _ in range(3):
        new_demo_day()
        demo.play("flexible_deadline").go("13:15")
        demo.dismiss("treasurer", demo.case())
    row = demo.rows(LimitSuggestion)[0]
    assert row.status == "pending" and 15 < row.new_minutes <= 60
    with changing() as session:
        answer_suggestion(session, demo.users["treasurer"], row.id, True)
    party = demo.rows(Counterparty, Counterparty.id == row.counterparty_id)[0]
    assert party.tolerance_minutes == row.new_minutes
