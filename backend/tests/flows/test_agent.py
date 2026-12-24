"""P1.2 and P1.3: the whole investigation, with a pretend model that behaves well or badly."""
import json

import pytest
from sqlalchemy.exc import DBAPIError

from app.api.v1.agent.services.agent_jobs import read_new_replies, run_investigation
from app.api.v1.agent.services.groq_client import ModelUnavailable
from app.api.v1.agent.services.investigator import investigate
from app.api.v1.agent.services.tools.snapshot import take_snapshot
from app.models import BankMessage, Investigation


class PretendModel:
    """Plays a list of tool calls, and remembers what it was sent."""

    def __init__(self, *steps):
        self.steps, self.sent = list(steps), []

    def chat(self, model, messages, seconds, **options):
        self.sent.append(json.dumps(messages))
        step = self.steps.pop(0) if self.steps else None
        if step is None:
            raise ModelUnavailable("test")
        name, data = step
        return {"content": "", "tool_calls": [{"id": f"t{len(self.sent)}", "type": "function", "function": {
            "name": name, "arguments": json.dumps(data)}}]}


READS = [("get_receipts_today", {}), ("get_past_delays", {})]


def _report(text="KST-88210 was due at 13:00.", records=("FL-3",), message="Subject: KST-88210\n\nPlease check."):
    return ("submit_report", {"cause": "Not known yet.", "message": message,
                              "claims": [{"text": text, "records": list(records)}]})


def test_good_report_is_used_and_names_stay_inside(demo):
    demo.go("13:30")
    model = PretendModel(*READS, _report())
    report = investigate(take_snapshot(demo.case().id), model)
    assert report.mode == "agent" and report.claims[0]["records"] == ["FL-3"]
    everything = " ".join(model.sent)
    assert "Kestrel" not in everything and "Atlas" not in everything and "Meridian" not in everything
    assert len(report.tool_calls) <= 8


def test_agent_must_look_for_a_shared_cause_before_it_finishes(demo):
    demo.go("13:30")
    model = PretendModel(_report(), *READS, _report())
    report = investigate(take_snapshot(demo.case().id), model)
    assert report.mode == "agent" and "Read these first" in model.sent[1]


@pytest.mark.parametrize("bad", [
    _report("$9M is late."), _report(records=("FL-999",)), ("submit_report", {"wrong": 1}), None])
def test_bad_or_missing_answers_use_the_template(demo, bad):
    demo.go("13:30")
    report = investigate(take_snapshot(demo.case().id), PretendModel(*READS, bad))
    assert report.mode == "template" and report.claims and report.draft.startswith("Subject:")


def test_message_never_shows_our_own_position(demo):
    demo.go("13:30")
    report = investigate(take_snapshot(demo.case().id), PretendModel(
        *READS, _report(message="Subject: Help\n\nWe are $3M short, so please pay.")))
    assert "$3M" not in report.draft and "template" in report.note


def test_a_model_that_never_stops_is_stopped(demo):
    demo.go("13:30")
    model = PretendModel(*[("get_account_movements", {})] * 30)
    report = investigate(take_snapshot(demo.case().id), model)
    assert report.mode == "template" and len(report.tool_calls) <= 8


def test_shared_cause_is_found_without_a_model(demo):
    demo.go("13:30").play("many_late")
    hero = demo.cases("late_receipt")[0]
    run_investigation(hero.id)
    saved = demo.rows(Investigation, Investigation.case_id == hero.id)[0]
    assert "may be one shared problem" in saved.cause and "Atlas Clearing" in saved.cause


def test_bank_reply_is_read(demo):
    demo.go("13:30").play("bank_reply")
    read_new_replies()
    assert demo.rows(BankMessage)[0].category == "compliance_hold"
    read_new_replies()
    assert demo.moves(demo.case()).count("bank_reply") == 1


@pytest.mark.parametrize("kind", ["wrong_amount", "duplicate_credit", "unusual_cash"])
def test_every_kind_of_case_has_an_explanation(demo, kind):
    demo.go("13:05").play(kind).go("13:10" if kind != "unusual_cash" else "13:31")
    case = demo.case({"duplicate_credit": "duplicate"}.get(kind, kind))
    report = investigate(take_snapshot(case.id))
    assert report.cause and report.draft


def test_the_database_refuses_writes_from_the_agent(database):
    from sqlalchemy import text

    from app.core.database import read_only_scope
    with pytest.raises(DBAPIError, match="read-only"), read_only_scope() as session:
        session.execute(text("INSERT INTO clem.app_state VALUES ('x', '{}')"))
