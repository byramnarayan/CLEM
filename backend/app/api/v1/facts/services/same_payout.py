"""
File:    app/api/v1/facts/services/same_payout.py
Feature: Read bank data and match feeds (1, 2)
Purpose: A repeating payout and the plan of the day can hold the same payment. CLEM asks a person. Until the answer,
         money that leaves counts twice, and money that comes counts once. That is the careful side.
"""
from datetime import datetime

from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.history import SYSTEM, move_case
from app.api.v1.cases.services.lifecycle import CLOSED
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.repeating import MARK
from app.core.errors import Conflict
from app.core.money import show_money
from app.models import ExpectedFlow, User
from app.worker.day import Day

IN_DOUBT, CANCELLED = "doubt", "cancelled"
KIND = "payout_twice"


def find_twice(pipeline, now: datetime) -> None:
    day: Day = pipeline.day
    for payout in [f for f in day.flows.values() if f.reference.startswith(MARK) and f.status == "open"]:
        if f"payout:{payout.id}" in day.cases or payout.settled_amount:
            continue
        other = _the_same(day, payout)
        if other is None:
            continue
        account = day.reference.accounts[payout.account_id]
        money, bank = show_money(payout.amount, account.currency), day.reference.parties[payout.counterparty_id].name
        coming = payout.direction == "in"
        if coming:
            payout.status = IN_DOUBT
        pipeline.open_case(
            f"payout:{payout.id}", KIND, f"{money} {'from' if coming else 'to'} {bank} may be planned twice", now,
            f"The repeating payout {payout.reference} and {other.reference} in the plan have the same account, bank, "
            f"amount and day. Until a person answers, {'only one of them counts' if coming else 'both count'}.",
            [f"FL-{payout.id}", f"FL-{other.id}"], account_id=payout.account_id, expected_id=payout.id)


def _the_same(day: Day, payout: ExpectedFlow) -> ExpectedFlow | None:
    def what(flow: ExpectedFlow) -> tuple:
        return flow.account_id, flow.counterparty_id, flow.direction, flow.amount, day.day_of(flow)
    return next((f for f in day.flows.values() if not f.reference.startswith(MARK) and f.kind != "funding"
                 and f.status in ("open", "settled") and what(f) == what(payout)), None)


def answer_twice(pipeline, user: User, case_id: int, same: bool, reason: str) -> None:
    need(user, "match")
    day: Day = pipeline.day
    case = find_open_case(day, case_id)
    payout = day.flows.get(case.expected_id) if case.type == KIND else None
    if payout is None or payout.status not in ("open", IN_DOUBT) or same and payout.settled_amount:
        raise Conflict("This payment does not wait for an answer.", "answered")
    reason = need_reason(reason)
    payout.status = CANCELLED if same else "open"
    said = f"It is one payment, so {payout.reference} is taken out of the plan of this day." if same else \
        "They are two payments, so both count."
    move_case(day.session, case, CLOSED, user.name, day.now, f"{said} {reason}", [f"FL-{payout.id}"])


def end_cancelled(day: Day, now: datetime) -> None:
    """Two people cancelled the payment, so nobody waits for it any more."""
    for case in day.open_cases():
        flow = day.flows.get(case.expected_id) if case.expected_id else None
        if flow is not None and flow.status == CANCELLED:
            move_case(day.session, case, CLOSED, SYSTEM, now,
                      f"{flow.reference} was cancelled in the plan by two people.", [f"FL-{flow.id}"])
