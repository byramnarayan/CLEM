"""
File:    app/api/v1/cases/services/deadline_clock.py
Feature: Case handling (5)
Purpose: Every open case has a clock. First a reminder, then the on-call senior takes over.
Moved:   from app/cases/clocks.py. Only the imports changed.
"""
from datetime import datetime, timedelta

from app.api.v1.cases.services.history import SYSTEM, record
from app.api.v1.cases.services.lifecycle import ACCEPTING
from app.core.clock import show_time
from app.models import Case, Proposal
from app.worker.day import Day

DEFAULT_MINUTES = {"duplicate": 60, "unusual_cash": 60, "overpayment": 60, "feed_silent": 30, "late_receipt": 60,
                   "wrong_amount": 60, "opening_differs": 60, "payout_twice": 60}


def _start(case: Case, ends: datetime, label: str) -> None:
    if case.clock_ends_at != ends or case.clock_label != label:
        case.clock_ends_at, case.clock_label, case.reminded = ends, label, False


def _after_approval(day: Day, case: Case, approved: Proposal,
                    now: datetime) -> tuple[datetime, str]:
    """The decision is made. The clock now follows the thing that must happen next."""
    waiting = day.open_funding(case)
    payment = day.flows.get(approved.payment_id or case.payment_id or 0)
    if payment and any(day.not_confirmed(f) for f in waiting):
        return payment.due_at, "Ask the lender before"
    if waiting:
        confirm = timedelta(minutes=float(day.setting("confirm_minutes")))
        return max(f.due_at for f in waiting) + confirm, "Funding confirmed by"
    if payment and approved.option != "hold":
        # The bank record can come a few minutes after the deadline.
        return payment.due_at + timedelta(minutes=15), "Watch until"
    if case.clock_label == "Finish by" and case.clock_ends_at:
        return case.clock_ends_at, "Finish by"
    return now + timedelta(minutes=DEFAULT_MINUTES[case.type]), "Finish by"


def set_clock(day: Day, case: Case, result: dict | None, now: datetime) -> None:
    waiting = day.pending_proposal(case)
    if waiting:
        limit = timedelta(minutes=float(day.setting("approval_minutes")))
        _start(case, waiting.proposed_at + limit, "Approve by")
    elif approved := day.current_decision(case):
        ends, label = _after_approval(day, case, approved, now)
        _start(case, ends, label)
    elif result and result["decide_by"]:
        decide_by = datetime.fromisoformat(result["decide_by"])
        # When a problem appears after the last safe moment, people still get time to answer.
        appeared = case.opened_at
        if case.account_id and not day.feed_ok(case.account_id):
            appeared = max(appeared, day.feed_silent_at(case.account_id))
        least = appeared + timedelta(minutes=float(day.setting("approval_minutes")))
        _start(case, max(decide_by, least), "Decide by" if decide_by >= least else "Decide now, before")
    elif case.clock_ends_at is None or case.clock_label != "Finish by":
        _start(case, now + timedelta(minutes=DEFAULT_MINUTES[case.type]), "Finish by")


def reminder_time(day: Day, case: Case) -> timedelta:
    """How long before the end people are reminded. An approval is short, so remind them half way."""
    usual = timedelta(minutes=float(day.setting("reminder_minutes")))
    if day.pending_proposal(case):
        return min(usual, timedelta(minutes=float(day.setting("approval_minutes"))) / 2)
    return usual


def check_clock(day: Day, case: Case, now: datetime) -> None:
    if case.clock_ends_at is None or case.step == ACCEPTING:
        return
    waiting = day.pending_proposal(case)
    who = "The checker" if waiting else day.reference.users[case.owner_id].name
    ends = show_time(case.clock_ends_at)
    if now > case.clock_ends_at:
        if not case.escalated:
            senior = day.owner_for("senior")
            missed = "did not answer" if waiting else "did not finish"
            found = f"Found late, because CLEM was off: this ended at {ends}" if day.was_off \
                else f"{who} {missed} by {ends}"
            record(day.session, case, "escalated", SYSTEM, now,
                   f"{found}. {senior.name} now owns this case. CLEM took no action itself.")
            case.escalated, case.owner_id = True, senior.id
        return
    if not case.reminded and now >= case.clock_ends_at - reminder_time(day, case) and now > case.opened_at:
        record(day.session, case, "reminder", SYSTEM, now, f"{who} was reminded. {case.clock_label} {ends}.")
        case.reminded = True
