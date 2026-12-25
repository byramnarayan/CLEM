"""The cards beside the account plans, over both demo days. It lists every difference and saves nothing in CLEM.

It starts new demo days, so it CLEARS THE DAY in the database it uses. Point DATABASE_URL at a local test database.
Run it from the backend folder:  uv run python ../scripts/compare_plans.py > ../docs/plan-comparison.md
"""
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ["AGENT_ENABLED"], os.environ["FORECASTER"] = "false", "simple"

from app.api.v1.decision.services.planner.compare import compare  # noqa: E402
from app.api.v1.simulator.services.demo_buttons import SCENARIOS, play  # noqa: E402
from app.core.clock import at_local, zone  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import session_scope  # noqa: E402
from app.core.errors import ClemError  # noqa: E402
from app.setup import new_demo_day, prepare  # noqa: E402
from app.worker.day import Day  # noqa: E402
from app.worker.engine import change_bank_plan, move_clock, read_clock  # noqa: E402

TIMES = ("13:15", "13:30", "13:45", "14:00", "14:15", "15:30")


def now():
    with session_scope() as session:
        return read_clock(session)["now"]


def one_day(button: str | None, day: str = "usual") -> list[tuple]:
    """The differences at each time. A button is pressed at 13:05."""
    new_demo_day(day)
    today, rows = now().astimezone(zone()).date(), []
    if button:
        move_clock(at_local(today, "13:05"))
        change_bank_plan(lambda session, moment: play(session, button, moment))
    for time in TIMES:
        move_clock(at_local(today, time))
        for account in compare(Day(None, now()))["accounts"]:
            rows += [(time, account["account"], d["payment"], d["what"], d["card"], d["plan"])
                     for d in account["differences"]]
    return rows


def show(rows: list[tuple]) -> None:
    if not rows:
        print("No difference.\n")
        return
    print("| Time | Account | Payment | What | Card | Plan |\n|---|---|---|---|---|---|")
    print("\n".join("| " + " | ".join(row) + " |" for row in rows) + "\n")


def main() -> None:
    if urlsplit(get_settings().database_url).hostname not in ("127.0.0.1", "localhost"):
        sys.exit("This script clears the day. Use a local database.")
    prepare()
    print("# The cards beside the account plan\n")
    print(f"Every difference on the usual demo day at {', '.join(TIMES)}, once without a button and once for each demo")
    print("button, pressed at 13:05. The day with two late receipts is at the end.")
    print("Made-up data. Made by `scripts/compare_plans.py`.\n")
    for button in (None, *SCENARIOS):
        print(f"## {SCENARIOS[button][0] if button else 'The usual day'}\n")
        try:
            show(one_day(button))
        except ClemError as error:
            print(f"Not possible at 13:05: {error.message}\n")
    print("## The day with two late receipts\n")
    show(one_day(None, "two_late"))


if __name__ == "__main__":
    main()
