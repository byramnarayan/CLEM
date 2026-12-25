"""Phase 8, part D: only a passed test and two people turn it on. The model here is a stand-in, not Chronos."""
from datetime import date, timedelta

import pytest

from app.api.v1.estimates.services.chronos_forecast import chronos
from app.api.v1.proof.services import covariate_test
from app.api.v1.proof.services.proof_run import proof_jobs
from app.core.config import get_settings
from app.models import CovariateTest, Forecast
from tests.flows.live_system import ACCOUNT, Live
from tests.flows.test_live_system import demo_again, live  # noqa: F401  both are fixtures


@pytest.fixture
def model(monkeypatch):
    def many(jobs, slots):
        return [[{"low": -20.0, "middle": 0.0, "high": 20.0}] * (slots - len(today)) for _, today, _ in jobs]
    monkeypatch.setattr(get_settings(), "forecaster", "auto")
    monkeypatch.setattr(chronos, "_pipeline", object())
    monkeypatch.setattr(chronos, "forecast_many", many)
    monkeypatch.setattr(chronos, "forecast", lambda days, today, slots: many([(days, today, None)], slots)[0])


def wait() -> None:
    proof_jobs._pool.submit(lambda: None).result(timeout=60)


def history(live: Live, count: int) -> None:  # noqa: F811
    first = date(2027, 3, 1) - timedelta(days=count)
    live.load("past_unplanned", *({"account": ACCOUNT, "date": first + timedelta(days=n), "half_hour": "10:00",
                                   "net_amount": -500 - n} for n in range(count)))


def shown(live: Live, who: str = "mona") -> dict:  # noqa: F811
    return live.get("/proof/covariates", who)["accounts"][0]


def test_two_people_turn_it_on_and_one_turns_it_off(live, model, monkeypatch):  # noqa: F811
    live.account()
    number = live.position()["id"]
    path = f"/proof/covariates/{number}"
    assert live.post(f"{path}/test", {}, "anna").status_code == 403
    assert live.post(f"{path}/test", {}, "mona").json()["code"] == "too_few_days"
    history(live, 64)
    assert live.post(f"{path}/test", {}, "mona").is_success
    wait()
    test = shown(live)["test"]
    assert test["status"] == "finished" and not test["passed"] and "250 real past days" in test["lacks"][0]
    assert live.post(f"{path}/ask", {"turn_on": True, "reason": ""}, "mona").json()["code"] == "not_passed"

    monkeypatch.setattr(covariate_test, "lacks", lambda result: [])
    live.post(f"{path}/test", {}, "mona")
    wait()
    assert live.post(f"{path}/ask", {"turn_on": True, "reason": "It is better"}, "mona").is_success
    assert live.post(f"{path}/answer", {"approve": True, "reason": ""}, "mona").status_code == 403
    assert not shown(live)["on"] and shown(live, "sven")["may_answer"]
    live.at("10:01")
    assert live.rows(Forecast)[-1].covariates is None
    assert live.post(f"{path}/answer", {"approve": True, "reason": ""}, "sven").is_success
    live.at("10:31")
    assert "weekday" in live.rows(Forecast)[-1].covariates and shown(live)["on"]
    assert "weekday" in live.position()["forecast"]["knows"]

    monkeypatch.setattr(covariate_test, "lacks", lambda result: ["It got worse."])
    live.at("2027-04-05 09:00", look=False)
    live.at("2027-04-05 09:00")
    proof_jobs.look_for_work()  # a month later CLEM tests again by itself
    wait()
    assert live.rows(CovariateTest)[-1].run_by == covariate_test.BY_ITSELF and shown(live)["warning"]
    assert live.post(f"{path}/ask", {"turn_on": False, "reason": "It got worse"}, "mona").is_success
    assert not shown(live)["on"]


def test_only_a_senior_sets_the_paydays(live):  # noqa: F811
    put = live.post("/proof/pay-days", {"days": [25]}, "mona")
    assert put.status_code == 403
    assert live.post("/proof/pay-days", {"days": [31, 15]}, "sven").is_success
    assert live.get("/proof/covariates", "mona")["pay_days"] == [15, 31]
