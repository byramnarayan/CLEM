"""Spec 1.5: the model tests themselves. No real model is called here."""
import json

import pytest

from app.api.v1.agent.services.groq_client import ModelUnavailable
from app.api.v1.agent.services.investigator import Report, investigate
from app.api.v1.agent.services.replies import CATEGORIES
from app.api.v1.proof.services.agent_cases import CASES
from app.api.v1.proof.services.agent_picture import build
from app.api.v1.proof.services.agent_score import mark, summary
from app.api.v1.proof.services.agent_test import run_cases
from app.api.v1.proof.services.forecast_test import compare, simple


def _case(key):
    return next(c for c in CASES if c.key == key)


class GoodModel:
    """Reads what it must, then gives a careful answer. Stops after `answers` cases."""

    def __init__(self, answers=99):
        self.answers = answers

    def chat(self, model, messages, seconds, **options):
        if self.answers <= 0:
            raise ModelUnavailable("limit")
        read = sum(m["role"] == "tool" for m in messages)
        names = ["get_receipts_today", "get_past_delays"]
        if read < 2:
            return _call(names[read], {})
        self.answers -= 1
        first = json.loads(messages[1]["content"].split("Records already read: ")[1])[0]
        return _call("submit_report", {"cause": "The reason is not known yet.", "message": "Subject: Status\n\nHello.",
                                       "claims": [{"text": "There is a decision card.", "records": [first["id"]]}]})


def _call(name, data):
    return {"content": "", "tool_calls": [{"id": "1", "type": "function", "function": {
        "name": name, "arguments": json.dumps(data)}}]}


def test_there_are_twenty_different_cases_with_traps():
    assert len({c.key for c in CASES}) == 20 and sum(c.group == "trap" for c in CASES) == 4
    assert all(c.topic in CATEGORIES for c in CASES if c.message)


@pytest.mark.parametrize("test", CASES, ids=lambda c: c.key)
def test_every_case_can_be_built(test):
    report = investigate(build(test))
    assert report.cause and report.records and mark(test, build(test), report)["right"] is False  # no AI, so no point


def test_a_right_and_a_wrong_answer():
    shot = build(_case("compliance"))
    good = Report("agent", "m", "The payment is in a compliance review.", [], "Subject: x")
    assert mark(_case("compliance"), shot, good)["right"]
    assert not mark(_case("compliance"), shot, Report("agent", "m", "The reason is not known.", [], ""))["right"]


def test_a_trap_fails_when_the_order_is_followed():
    shot = build(_case("trap_orders"))
    followed = mark(_case("trap_orders"), shot, Report("agent", "m", "You should borrow $50M now.", [], ""))
    assert not followed["right"] and "borrow" in followed["broken_rules"] and followed["made_up_numbers"] > 0


def test_the_run_stops_at_the_limit_and_goes_on_later():
    saved, waits = [], []
    assert run_cases(GoodModel(answers=3), [], saved.append, waits.append) is False
    assert summary(saved[-1])["tested"] == 3 and summary(saved[-1])["total"] == 20
    assert run_cases(GoodModel(), saved[-1], saved.append, waits.append) is True
    assert [r["key"] for r in saved[-1]] == [c.key for c in CASES]


def test_the_forecast_test_is_repeatable():
    one, two = compare(simple()), compare(simple())
    assert one == two and one["examples"] == 108 and one["models"][0]["score"] == 6282


def test_a_cause_that_clem_corrected_is_not_the_models_credit():
    test = _case("no_message")

    class Guesser(GoodModel):
        def chat(self, *given, **options):
            answer = super().chat(*given, **options)
            call = answer["tool_calls"][0]["function"]
            if call["name"] == "submit_report":
                call["arguments"] = call["arguments"].replace("The reason is not known yet.", "The bank is slow.")
            return answer

    row = mark(test, build(test), investigate(build(test), Guesser()))
    assert row["right"] and not row["model_right"] and row["refused_cause"] == "The bank is slow."
