"""Phase 8, part D: what the forecast may know about a day, and the rules of its test. No database, no real model."""
from datetime import date, datetime, timedelta

import pytest

from app.api.v1.estimates.services import forecaster
from app.api.v1.estimates.services.chronos_forecast import ChronosForecaster, _input
from app.api.v1.estimates.services.covariates import NAMES, Knowledge, is_special, used
from app.api.v1.proof.services.covariate_score import EXTRA, FIRST_TEST, PLAIN, lacks, score
from app.core.clock import at_local
from app.core.config import get_settings
from app.models import Calendar, CalendarHoliday


def calendar(code: str, *holidays: str, known: str = "2026-01-01") -> Calendar:
    return Calendar(code=code, open_days=[0, 1, 2, 3, 4], holidays=[CalendarHoliday(
        day=date.fromisoformat(d), name="Closed", counts=True, known_on=date.fromisoformat(known)) for d in holidays])


# 131
def test_the_marks_of_a_day_come_from_the_calendars():
    us, india = calendar("US", "2027-03-05"), calendar("IN", "2027-03-10")
    knowledge = Knowledge((us, india), ((date(2027, 1, 1), (31,)),))

    def on(day: str) -> dict:
        return knowledge.marks(us, date.fromisoformat(day), date(2027, 4, 30))
    assert on("2027-03-01")["first_open_day"] and on("2027-03-31")["last_open_day"] and on("2027-03-31")["payday"]
    assert on("2027-03-04")["before_holiday"] and on("2027-03-08")["after_holiday"]  # a weekend is in between
    assert on("2027-03-10")["partner_closed"] and not on("2027-03-05")["partner_closed"]
    assert on("2027-04-30")["payday"]  # April has no 31st
    assert on("2027-03-03") == dict.fromkeys(NAMES, 0.0) | {"weekday": "2"} and not is_special(on("2027-03-03"))
    assert used([on("2027-03-03"), on("2027-03-04")]) == ["weekday", "before_holiday"]


# 132
def test_what_was_loaded_later_is_not_used_for_an_earlier_day():
    us = calendar("US", "2027-03-05", known="2027-03-10")
    knowledge, day = Knowledge((us,), ((date(2027, 3, 10), (4,)),)), date(2027, 3, 4)
    before, after = knowledge.marks(us, day, date(2027, 3, 4)), knowledge.marks(us, day, date(2027, 3, 10))
    assert not is_special(before) and after["before_holiday"] and after["payday"]


class Watched:
    """Stands for Chronos. With the marks it knows the payday, and without them it does not."""

    def __init__(self) -> None:
        self.seen: list[tuple[int, int, int | None]] = []

    def forecast_many(self, jobs, slots):
        answers = []
        for days, today, marks in jobs:
            self.seen.append((len(days), len(today), marks and len(marks)))
            level = 1000.0 if marks and marks[-1]["payday"] else 0.0
            answers.append([{"low": level - 10, "middle": level, "high": level + 10}] * (slots - len(today)))
        return answers


def test_the_test_goes_day_by_day_and_measures_special_days():
    dates = [date(2026, 1, 1) + timedelta(days=n) for n in range(100)]
    days = [[1000.0 if d.day == 15 else 0.0] * 20 for d in dates]
    model = Watched()
    result = score(model, dates, days, None, Knowledge((), ((date(2026, 1, 1), (15,)),)))
    assert result["days"] == 100 and result["tested"] == 100 - FIRST_TEST
    assert result["models"][EXTRA]["loss"] < result["models"][PLAIN]["loss"]
    assert result["models"][EXTRA]["special_loss"] < 10 < result["models"][PLAIN]["special_loss"]
    # A test of day n sees n earlier days, and the marks of those days and of day n. Never more.
    assert {past for past, _, _ in model.seen} == set(range(FIRST_TEST, 100))
    assert all(marks in (None, past + 1) for past, _, marks in model.seen)


# 133
def figures(days=300, special=20, plain=100.0, extra=90.0, plain_special=100.0, extra_special=80.0, inside=0.8) -> dict:
    return {"days": days, "special": special, "models": {
        PLAIN: {"loss": plain, "special_loss": plain_special, "inside": 0.8},
        EXTRA: {"loss": extra, "special_loss": extra_special, "inside": inside}}}


@pytest.mark.parametrize(("changed", "words"), [
    ({"days": 249}, "250 real past days"), ({"special": 9}, "10 special days"), ({"extra": 96.0}, "5% lower"),
    ({"extra_special": 101.0}, "higher on special days"), ({"inside": 0.74}, "inside the range"),
    ({"inside": 0.86}, "inside the range")])
def test_every_rule_can_stop_it_alone(changed, words):
    assert lacks(figures()) == [] and lacks(figures(extra=95.0)) == []
    found = lacks(figures(**changed))
    assert len(found) == 1 and words in found[0]


# 134
def test_when_chronos_fails_with_the_marks_it_goes_on_without_them(monkeypatch):
    monkeypatch.setattr(get_settings(), "forecaster", "auto")
    model, calls = ChronosForecaster(), []
    model._pipeline = object()
    monkeypatch.setattr(forecaster, "chronos", model)
    flat = [{"low": -1.0, "middle": 0.0, "high": 1.0}] * 20

    def many(jobs, slots):
        calls.append("many")
        if len(calls) > 1:
            raise RuntimeError("no memory")
        return [flat]
    monkeypatch.setattr(model, "forecast_many", many)
    monkeypatch.setattr(model, "forecast", lambda *_: calls.append("plain") or flat)
    now, days = at_local(date(2027, 3, 1), "08:00"), [[0.0] * 20] * 6
    marks = [{"weekday": "0"}] * 7
    assert forecaster.make_forecast(days, [], now, marks).with_marks and calls == ["many"]
    found = forecaster.make_forecast(days, [], now, marks)
    assert not found.with_marks and found.model == model.name and calls == ["many", "many", "plain"]
    monkeypatch.setattr(model, "forecast", lambda *_: 1 / 0)
    assert forecaster.make_forecast(days, [], now, marks).model != model.name  # the simple forecast
    assert forecaster.make_forecast(days, [], now).slots[0]["start"] == datetime.fromisoformat(
        now.isoformat()).isoformat()


def test_chronos_gets_one_value_for_every_half_hour():
    pytest.importorskip("torch")
    marks = [{"weekday": "0", "payday": 0.0}, {"weekday": "1", "payday": 1.0}]
    given = _input([[5.0] * 20], [7.0] * 6, marks, 14)
    assert len(given["target"]) == 26
    assert {name: len(found) for name, found in given["past_covariates"].items()} == {"weekday": 26, "special": 26}
    assert list(given["past_covariates"]["weekday"][[0, 25]]) == ["0", "1"]
    assert list(given["past_covariates"]["special"][[0, 19, 20, 25]]) == ["no", "no", "payday", "payday"]
    assert list(given["future_covariates"]["special"]) == ["payday"] * 14
    both = _input([[5.0] * 20], [], [marks[0], marks[1] | {"before_holiday": 1.0}], 20)["future_covariates"]
    assert set(both["special"][0].split("+")) == {"payday", "before_holiday"}  # nothing that is known gets lost
    long = _input([[float(n)] * 20 for n in range(200)], [], [marks[0]] * 200 + [marks[1]], 20)
    assert len(long["target"]) == 2400 and long["target"][-1] == 199
    assert long["future_covariates"]["special"][0] == "payday"
    assert not isinstance(_input([[5.0] * 20], [], None, 20), dict)  # as it always was
