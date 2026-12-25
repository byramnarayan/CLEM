"""
File:    app/api/v1/cases/services/funding_check.py
Feature: Case handling (5)
Purpose: Approved funding that no bank record shows. CLEM tells the on-call senior, who asks the lender.
         CLEM never borrows, reverses or cancels anything itself.
"""
from datetime import datetime, timedelta

from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.history import SYSTEM, move_case, record
from app.api.v1.cases.services.lifecycle import ACCEPTING, CLOSED, RESOLVING
from app.api.v1.cases.services.roles import need
from app.core.errors import ClemError, Conflict
from app.core.money import show_money
from app.models import Case, ExpectedFlow, User
from app.worker.day import Day


def check_funding(day: Day, now: datetime) -> None:
    """Overdue funding failed when we can see the account. When the feed is silent, nobody knows."""
    limit = timedelta(minutes=float(day.setting("confirm_minutes")))
    for case in day.open_cases():
        waiting = day.open_funding(case)
        for flow in [f for f in waiting if day.not_confirmed(f)]:
            _tell_senior_once(day, case, flow, now)
        lost = [f for f in waiting if now > f.due_at + limit and not day.not_confirmed(f)]
        if lost:
            _fail(day, case, lost, now)


def _amount(day: Day, flow: ExpectedFlow) -> str:
    return show_money(flow.amount, day.reference.accounts[flow.account_id].currency)


def _tell_senior_once(day: Day, case: Case, flow: ExpectedFlow, now: datetime) -> None:
    proposal = day.proposal_of(flow)
    if proposal is None or any(r.funding_id == flow.id for r in day.results.get(proposal.id, [])):
        return
    why = "The bank feed is silent, so CLEM cannot see if the money arrived"
    day.add_result(proposal, "not_confirmed", SYSTEM, f"{why}.", flow)
    _give_to_senior(day, case, now, f"{_amount(day, flow)} of approved funding ({flow.reference}) is not confirmed. "
                                    f"{why}. Please call the lender.", [f"FL-{flow.id}"])


def _give_to_senior(day: Day, case: Case, now: datetime, text: str, evidence: list[str]) -> None:
    senior = day.reference.first_user("senior")
    case.escalated, case.owner_id = True, senior.id
    record(day.session, case, "escalated", SYSTEM, now, f"{text} {senior.name} owns this case.", evidence)


def _fail(day: Day, case: Case, lost: list[ExpectedFlow], now: datetime) -> None:
    """The bank did not confirm it in time, so the case goes back, with the time that is left."""
    names, evidence, parts = " and ".join(f.reference for f in lost), [f"FL-{f.id}" for f in lost], False
    for flow in lost:
        flow.status, proposal = "failed", day.proposal_of(flow)
        if proposal:
            parts = parts or bool(proposal.parts)
            day.add_result(proposal, "failed", SYSTEM, "No bank record came in time.", flow)
    text = f"The funding {names} was not confirmed in time. Choose again."
    if parts:
        text = f"One part of the plan failed: {names} was not confirmed in time. The finished parts stay. " \
               "Choose again for the cash that is still missing."
    _send_back(day, case, now, SYSTEM, text, evidence)
    _give_to_senior(day, case, now, f"The funding {names} is overdue.", evidence)


def funding_taken_back(day: Day, flow: ExpectedFlow, now: datetime, why: str, evidence: list[str]) -> None:
    """The bank reversed a loan that had arrived. The gap is back, and a new loan needs two people again."""
    flow.status, proposal = "failed", day.proposal_of(flow)
    if proposal is None:
        return
    day.add_result(proposal, "failed", SYSTEM, why, flow)
    case = next((c for c in day.cases.values() if c.id == proposal.case_id), None)
    if case is None:
        return
    text = f"{why} The funding {flow.reference} is gone. Choose again."
    if case.step == CLOSED:
        case.confirming_event_id = None
        move_case(day.session, case, RESOLVING, SYSTEM, now, text, evidence)
    else:
        case.confirming_event_id = None
        _send_back(day, case, now, SYSTEM, text, evidence)
    _give_to_senior(day, case, now, f"The bank took back the funding {flow.reference}.", evidence)


def _send_back(day: Day, case: Case, now: datetime, by: str, text: str, evidence: list[str]) -> None:
    if case.step == ACCEPTING:
        move_case(day.session, case, RESOLVING, by, now, text, evidence)
    else:
        record(day.session, case, "funding_failed", by, now, text, evidence)


def record_answer(day: Day, user: User, case_id: int, funding_id: int, paid: bool, reason: str, contact: str) -> None:
    """What the lender said on the phone. Only a bank record makes it cash."""
    need(user, "confirm_funding")
    case = find_open_case(day, case_id)
    flow = next((f for f in day.open_funding(case) if f.id == funding_id), None)
    if flow is None or not day.not_confirmed(flow):
        raise Conflict("This funding does not wait for an answer from the lender.", "not_waiting")
    reason, contact = need_reason(reason), contact.strip()[:80]
    if len(contact) < 2:
        raise ClemError("Please write the name of the person you spoke to.", "contact_needed")
    proposal, evidence, said = day.proposal_of(flow), [f"FL-{flow.id}"], reason.rstrip(".")
    if paid:
        day.add_result(proposal, "lender_says_paid", user.name, reason, flow, contact)
        record(day.session, case, "lender_answer", user.name, day.now,
               f"{contact} at the lender says that {flow.reference} was paid. Reason: {said}. "
               "It stays not confirmed until a bank record arrives.", evidence)
        return
    flow.status = "failed"
    day.add_result(proposal, "failed", user.name, reason, flow, contact)
    _send_back(day, case, day.now, user.name,
               f"{contact} at the lender says that {flow.reference} was not paid. Reason: {said}. "
               f"{_amount(day, flow)} is missing again.", evidence)
