"""
File:    app/api/v1/stress/services/stress_run.py
Feature: Stress the day (10)
Purpose: What the stress page asks for. It only reads the day. Nothing here can change a case or
         reach a bank.
Moved:   from app/stress/service.py. Only the imports changed.
"""
from app.api.v1.cases.services.roles import may
from app.api.v1.decision.services.planner.plan_view import plan_lines
from app.api.v1.stress.services.explain import stress_explained
from app.api.v1.stress.services.picture import take_picture
from app.api.v1.stress.services.problems import NO_PROBLEM, Problems
from app.api.v1.stress.services.result import test_day
from app.api.v1.stress.services.saved_scenarios_view import all_scenarios
from app.api.v1.stress.services.weakest_point_finder import smallest_problems
from app.core.database import read_together
from app.core.errors import ClemError
from app.models import User
from app.worker.day import Day
from app.worker.engine import read_clock


def picture_now() -> dict:
    return take_picture(Day(None, read_together(read_clock)[0]["now"]))


def stress_page(user: User) -> dict:
    day = Day(None, read_together(read_clock)[0]["now"])
    picture = take_picture(day)
    feeds = {a["feed"]: {"code": a["feed"], "name": a["feed_name"], "ok": a["feed_ok"], "accounts": []}
             for a in picture["accounts"]}
    for account in picture["accounts"]:
        feeds[account["feed"]]["accounts"].append(account["name"])
    currency = {a["id"]: a["currency"] for a in picture["accounts"]}
    return {
        "now": picture["now"],
        "plans": plan_lines(day),
        "today": test_day(picture, NO_PROBLEM),
        "receipts": [{"reference": f["reference"], "party": f["party"], "amount": float(f["amount"]),
                      "due_at": f["due_at"], "late": f["late"], "currency": currency[f["account_id"]]}
                     for f in sorted(picture["flows"], key=lambda f: (f["due_at"], f["id"])) if f["direction"] == "in"],
        "feeds": list(feeds.values()),
        "smallest": smallest_problems(picture),
        "realistic_share": float(picture["realistic_share"]),
        "scenarios": all_scenarios(),
        "can_save": may(user, "save_scenario"),
        "explain": stress_explained(picture),
    }


def try_problems(problems: Problems) -> dict:
    """Run a test once. Nothing is saved."""
    picture = picture_now()
    check_feeds(picture, problems)
    return {"problems": problems.as_dict(), "result": test_day(picture, problems)}


def check_feeds(picture: dict, problems: Problems) -> None:
    unknown = set(problems.feeds_down) - {a["feed"] for a in picture["accounts"]}
    if unknown:
        raise ClemError(f"This bank feed does not exist: {', '.join(sorted(unknown))}.", "bad_feed")
