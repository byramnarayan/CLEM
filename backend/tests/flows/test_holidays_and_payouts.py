"""Phase 8, part C: the holiday file and repeating payouts. Tests 125 to 130."""
from datetime import date

import pytest
from alembic import command
from alembic.config import Config

from app.models import CalendarHoliday, ExpectedFlow, RepeatingPayment
from tests.flows.live_system import ACCOUNT, Live, M
from tests.flows.test_live_system import demo_again, live  # noqa: F401  both are fixtures


def holiday(day: str, name: str = "Closed", calendar: str = "US", **more) -> dict:
    return {"calendar": calendar, "date": day, "name": name, **more}


def payout(**more) -> dict:
    return {"name": "Salaries", "account": ACCOUNT, "bank": "Kestrel Bank", "direction": "out", "amount": 2 * M,
            "time": "15:00", "repeats": "weekly", "on": "tuesday", "if_closed": "day before", "fixed_deadline": "yes",
            "starts": "2027-01-01", **more}


def status(live: Live, reference: str) -> str:  # noqa: F811
    return live.rows(ExpectedFlow, ExpectedFlow.reference == reference)[0].status


def ask(live: Live, who: str = "dora", **values):  # noqa: F811
    return live.post("/settings/reference", {"kind": "payments", "values": values}, who)


# 125
def test_only_seniors_bring_holidays_and_the_other_senior_approves(live):  # noqa: F811
    live.account(calendar="US")
    refused = live.web("dora").post("/api/uploads/load", content=b"calendar,date,name,closes_early\nUS,2027-03-05,X,\n",
                                    params={"kind": "holidays", "number_format": "1,234.56", "name": "h.csv"})
    assert refused.status_code == 403
    bad = live.load("holidays", holiday("2027-03-05"), holiday("5 March"), who="sara")
    assert bad["refused"] and not bad["saved"] and bad["problem_count"] == 1
    assert live.load("holidays", holiday("2027-03-05"), holiday("2027-12-24", closes_early="13:00"),
                     who="sara")["waits_for_approval"] == 2
    waiting = [c["id"] for c in live.get("/settings/reference", "sara")["changes"] if c["status"] == "pending"]
    own = live.post("/settings/reference/answer", {"ids": waiting, "approve": True, "reason": ""}, "sara")
    assert own.status_code == 403 and live.rows(CalendarHoliday) == []
    live.approve("sven")
    live.at("2027-03-05 12:00")  # Friday in New York
    assert live.days()[-1].day == date(2027, 3, 8)
    live.at("2027-03-08 12:00")
    assert live.days()[-1].day == date(2027, 3, 8)
    live.checks_pass()


# 126
def test_a_holiday_file_never_moves_a_day_that_began(live):  # noqa: F811
    live.account(calendar="US")
    live.load("holidays", holiday("2027-02-15"), holiday("2027-03-01"), holiday("2027-03-05"), who="sara")
    live.approve()
    assert [h.counts for h in live.rows(CalendarHoliday)] == [False, False, True]
    live.at("12:00")
    assert [d.day for d in live.days()] == [date(2027, 3, 1)] and live.position()["balance"] == 10 * M
    found = live.load("holidays", holiday("2027-02-15"), holiday("2027-07-05"), who="sven")  # without March 5
    assert found["waits_for_approval"] == 2
    gone = [c["new"] for c in live.get("/settings/reference", "sara")["changes"] if c["new"].get("taken_away")]
    assert [g["date"] for g in gone] == ["2027-03-05"]  # and never March 1, which has begun
    live.approve("sara")
    live.at("2027-03-05 12:00")
    assert live.days()[-1].day == date(2027, 3, 5)


# 127
def test_a_year_without_holidays_is_visible_and_an_account_needs_a_calendar(live):  # noqa: F811
    live.account(calendar="US")
    assert live.position()["holidays_missing"] == [2027]
    live.load("holidays", holiday("2027-07-05"), who="sara")
    live.approve()
    assert live.position()["holidays_missing"] == []
    calendars = {c["code"]: c for c in live.get("/settings/reference")["calendars"]}
    assert [h["name"] for h in calendars["US"]["holidays"]] == ["Closed"] and calendars["US"]["years_missing"] == []
    row = {"code": "NEW-1", "name": "New", "bank": "Kestrel Bank", "currency": "USD", "opening_balance": 1,
           "opening_balance_date": live.day}
    assert live.load("accounts", row)["problems"][0]["column"] == "calendar"


# 128
def test_a_payout_is_planned_each_day_from_the_next_one_and_only_once(live):  # noqa: F811
    live.account()
    live.load("payouts", payout(), payout(name="Rent", on="monday"))
    assert live.rows(RepeatingPayment) == []
    live.approve()
    assert live.position()["flows"] == []  # today is Monday, and the plan of today is made
    live.at("2027-03-02 09:00")
    flows = live.position()["flows"]
    assert [(f["reference"], f["amount"], f["hard_deadline"]) for f in flows] == [("REP-1-20270302", 2 * M, True)]
    live.at("2027-03-02 09:01")
    live.at("2027-03-09 09:00")
    assert [f.reference for f in live.rows(ExpectedFlow)] == ["REP-1-20270302", "REP-2-20270308", "REP-1-20270309"]
    assert live.plan("REP-9", "out", 5, "15:00")["problem_count"] == 1  # nobody else uses these numbers
    live.load("payouts", payout(amount=3 * M), payout(name="Rent", on="monday", ends="2027-03-10"))
    live.approve()
    assert live.position()["flows"][-1]["amount"] == 2 * M  # it works from the next day
    live.at("2027-03-16 09:00")
    assert [float(f.amount) for f in live.rows(ExpectedFlow)][3:] == [3 * M]
    live.checks_pass()


def test_one_payment_changes_for_one_day_and_two_people_agree(live):  # noqa: F811
    live.account()
    live.load("payouts", payout())
    live.approve()
    live.at("2027-03-02 09:00")
    first = "REP-1-20270302"
    assert not ask(live, reference="CLEM-1-FUND-1", action="cancel", why="No").is_success
    assert ask(live, reference=first, action="change", amount="2500000", why="A bonus this week").is_success
    assert live.position()["flows"][0]["amount"] == 2 * M
    live.approve()
    assert live.position()["flows"][0]["amount"] == 2.5 * M
    assert ask(live, reference=first, action="cancel", why="Paid from another bank").is_success
    live.approve()
    assert status(live, first) == "cancelled"
    live.at("2027-03-09 09:00")
    assert [(f["reference"], f["amount"]) for f in live.position()["flows"]] == [("REP-1-20270309", 2 * M)]


def test_a_cancelled_receipt_ends_its_case(live):  # noqa: F811
    live.account()
    live.plan("REC-1", "in", M, "09:10")
    live.at("09:40")
    assert live.cases("late_receipt")[0].step != "closed"
    assert ask(live, reference="REC-1", action="cancel", why="The deal is off").is_success
    live.approve()
    assert live.cases("late_receipt")[0].step == "closed" and status(live, "REC-1") == "cancelled"


# 129
@pytest.mark.parametrize(("direction", "counted"), [("out", -4 * M), ("in", 2 * M)])
def test_a_payout_that_is_also_in_the_plan_is_asked_about(live, direction, counted):  # noqa: F811
    live.account()
    live.load("payouts", payout(direction=direction, fixed_deadline="no"))
    live.approve()
    live.plan("DAY-1", direction, 2 * M, "15:00", day="2027-03-02")
    live.at("2027-03-02 09:00")

    def planned() -> float:
        return round(live.position()["planned"][-1]["balance"] - 10 * M, 2)
    case = live.cases("payout_twice")
    assert len(case) == 1 and planned() == counted
    assert live.get(f"/cases/{case[0].id}")["can"]["answer_twice"]
    body = {"same": True, "reason": "The plan has it"}
    assert live.post(f"/cases/{case[0].id}/same-payout", body, "carl").status_code == 403
    assert live.post(f"/cases/{case[0].id}/same-payout", body, "anna").is_success
    assert live.post(f"/cases/{case[0].id}/same-payout", body, "anna").status_code == 409
    assert planned() == counted / abs(counted) * 2 * M and status(live, "REP-1-20270302") == "cancelled"
    live.at("2027-03-02 10:00")
    assert len(live.cases("payout_twice")) == 1


def test_two_payments_that_look_the_same_both_count_after_the_answer(live):  # noqa: F811
    live.account()
    live.load("payouts", payout(direction="in"))
    live.approve()
    live.plan("DAY-1", "in", 2 * M, "15:00", day="2027-03-02")
    live.at("2027-03-02 09:00")
    case = live.cases("payout_twice")[0]
    assert status(live, "REP-1-20270302") == "doubt"
    assert live.post(f"/cases/{case.id}/same-payout", {"same": False, "reason": "Two"}, "anna").is_success
    assert live.position()["planned"][-1]["balance"] == 14 * M and len(live.cases("payout_twice")) == 1


# 130
def test_the_forecast_forgets_a_payout_that_is_planned_now(live):  # noqa: F811
    live.account()
    days = [f"2027-02-{n:02d}" for n in range(1, 27)]
    live.load("past_unplanned", *({"account": ACCOUNT, "date": d, "half_hour": "15:00",
                                   "net_amount": -2_010_000 if date.fromisoformat(d).weekday() == 1 else -10_000}
                                  for d in days))
    live.load("payouts", payout())
    live.approve()
    row = live.get("/settings/reference")["payouts"][0]
    assert [p["day"] for p in row["past"]] == ["2027-02-02", "2027-02-09", "2027-02-16", "2027-02-23"]
    path = f"/settings/payouts/{row['id']}/clean"
    assert live.post(path, {"days": ["2027-02-03"]}, "dora").status_code == 409
    assert live.post(path, {"days": [p["day"] for p in row["past"]]}, "carl").status_code == 403
    before = live.position()["forecast"]["slots"]
    assert live.post(path, {"days": [p["day"] for p in row["past"]]}, "dora").json() == {"cleaned": 4}
    after = live.position()["forecast"]["slots"]
    assert min(s["low"] for s in before) < -500_000 and min(s["low"] for s in after) >= -20_000
    assert live.get("/settings/reference")["payouts"][0]["past"] == []


def test_the_undo_stops_while_there_are_holidays_and_payouts(live):  # noqa: F811
    live.account()
    live.load("payouts", payout())
    live.approve()
    with pytest.raises(RuntimeError, match="1 approved"):
        command.downgrade(Config("alembic.ini"), "0012")
    assert len(live.rows(RepeatingPayment)) == 1
