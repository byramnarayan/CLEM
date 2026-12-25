"""A demo day where USD Custody has $12M and only the payments of the acceptance tests (spec section 8)."""
from datetime import timedelta

from sqlalchemy import delete, select

from app.api.v1.facts.services.readers.file_upload import load_file
from app.core.clock import zone
from app.models import Account, ExpectedFlow, SimEvent
from app.worker.engine import changing

ACCOUNT = "CUSTODY-USD-1"
HEAD = "reference,account,counterparty,direction,kind,amount,currency,date,time,fixed_deadline,late_charge"
# plan.csv: reference, bank, direction, amount, time, fixed deadline
PLAN = (("EXT-1001", "Marlow Savings", "in", "5000000.00", "12:45", "no"),
        ("EXT-2001", "Oakhurst Bank", "out", "14000000.00", "14:00", "yes"),
        ("EXT-1002", "Fenwick Trust", "in", "11000000.00", "15:00", "no"))


def dates(demo) -> tuple:
    """Yesterday, today and tomorrow on the CLEM clock."""
    today = demo.at("12:00").astimezone(zone()).date()
    return today - timedelta(days=1), today, today + timedelta(days=1)


def start_clean_day(demo, plan=PLAN) -> None:
    with changing() as session:
        account = session.scalar(select(Account.id).where(Account.code == ACCOUNT))
        session.execute(delete(SimEvent).where(SimEvent.payload["account"].astext == ACCOUNT, SimEvent.done.is_(False)))
        session.execute(delete(ExpectedFlow).where(ExpectedFlow.account_id == account, ExpectedFlow.status == "open"))
    rows = [f"{ref},{ACCOUNT},{bank},{side},Trade,{amount},USD,{dates(demo)[1]},{at},{fixed},"
            for ref, bank, side, amount, at, fixed in plan]
    answer = load_file("expected_flows", "plan.csv", "\n".join([HEAD, *rows]).encode(), "1,234.56")
    assert answer["saved"], answer["problems"]
