"""Spec 1.1: the panel can show what the agent read, who chose it, and which model answered."""
from app.api.v1.agent.services.agent_jobs import run_investigation
from app.api.v1.agent.services.groq_client import ModelUnavailable
from app.api.v1.agent.services.investigator import investigate
from app.api.v1.agent.services.tools.snapshot import take_snapshot
from app.core.config import get_settings
from app.models import Investigation
from tests.flows.test_agent import READS, PretendModel, _report


class OnlySmallModel(PretendModel):
    def chat(self, model, messages, seconds, **options):
        if model == get_settings().groq_model:
            raise ModelUnavailable("busy")
        return super().chat(model, messages, seconds, **options)


def test_every_read_keeps_its_records_and_who_chose_it(demo):
    demo.go("13:30")
    report = investigate(take_snapshot(demo.case().id), PretendModel(*READS, _report()))
    assert [c["chosen_by"] for c in report.tool_calls] == ["clem"] * 4 + ["model"] * 2
    read = {r for c in report.tool_calls for r in c["records"]}
    assert read and read == set(report.records)
    assert report.records["FL-3"]["bank"] == "Kestrel Bank"  # people see the real name


def test_the_model_that_answered_is_named(demo):
    demo.go("13:30")
    shot = take_snapshot(demo.case().id)
    assert investigate(shot, PretendModel(*READS, _report())).model == get_settings().groq_model
    assert investigate(shot, OnlySmallModel(*READS, _report())).model == get_settings().groq_small_model


def test_a_rejected_claim_keeps_its_reason(demo):
    demo.go("13:30")
    name, data = _report()
    data["claims"].append({"text": "KST-88210 is $9M.", "records": ["FL-3"]})
    report = investigate(take_snapshot(demo.case().id), PretendModel(*READS, (name, data)))
    assert report.mode == "agent" and report.rejected[0]["problem"] == "It has a number that is not in the record."


def test_the_template_also_has_proof_and_it_does_not_change_later(demo):
    demo.go("13:30").play("many_late")
    case = demo.cases("late_receipt")[0]
    run_investigation(case.id)
    saved = demo.rows(Investigation, Investigation.case_id == case.id)[0]
    assert saved.mode == "template" and saved.tool_calls == []
    assert {r for c in saved.claims for r in c["records"]} <= set(saved.records)
    before = saved.records
    demo.go("14:00")
    assert demo.rows(Investigation, Investigation.case_id == case.id)[0].records == before


def test_a_guessed_reason_is_never_shown(demo):
    demo.go("13:30")
    name, data = _report()
    data["cause"] = "The clearing agent is probably slow today."
    shot = take_snapshot(demo.case().id)
    report = investigate(shot, PretendModel(*READS, (name, data)))
    assert report.mode == "agent" and "not known yet" in report.cause
    assert report.rejected[-1]["text"] == data["cause"] and "guesses" in report.rejected[-1]["problem"]


def test_a_reason_with_support_is_kept(demo):
    demo.go("13:30").play("bank_reply")
    name, data = _report()
    data["cause"] = "Their compliance team is checking the payment."
    report = investigate(take_snapshot(demo.case().id), PretendModel(*READS, (name, data)))
    assert report.cause == data["cause"] and report.rejected == []
