"""
File:    app/api/v1/cases/services/review.py
Feature: Case handling (5)
Purpose: Confirm, dismiss, finish and close a case.
Moved:   from app/cases/actions/review.py. Only the imports changed.
"""
from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.feedback import save_feedback
from app.api.v1.cases.services.history import move_case, record
from app.api.v1.cases.services.lifecycle import ACCEPTING, CLOSED, OWNER_ROLE
from app.api.v1.cases.services.opening_question import refuse_other_ways
from app.api.v1.cases.services.roles import need
from app.api.v1.estimates.learning.services.limit_suggestions import suggest_limits
from app.api.v1.facts.services.held_entries import change_status
from app.api.v1.facts.services.matching.matcher import share_out
from app.api.v1.facts.services.reversals import end_open_questions
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import show_money
from app.models import Case, Movement, User
from app.worker.day import Day
from app.worker.pipeline import Pipeline

MONEY_CASES = ("duplicate", "unusual_cash", "overpayment")  # about one movement, with no decision card of their own
DISMISS_REASONS = {
    "false_alarm": "False alarm: the money is simply slower than the limit",
    "real_money": "This is separate money that belongs to us, so count it",
    "known": "We already know about this",
    "wrong_data": "The data was wrong",
    "other": "Another reason",
}


def confirm(pipeline: Pipeline, user: User, case_id: int, note: str) -> None:
    need(user, "review")
    case = find_open_case(pipeline.day, case_id)
    record(pipeline.session, case, "confirmed_real", user.name, pipeline.day.now,
           f"Checked: this is a real problem. {note.strip()[:400]}".strip())


def dismiss(pipeline: Pipeline, user: User, case_id: int, reason_code: str, reason: str) -> None:
    need(user, "review")
    day = pipeline.day
    case = find_open_case(day, case_id)
    if reason_code not in DISMISS_REASONS:
        raise ClemError("Please pick a reason from the list.", "bad_reason")
    reason = need_reason(reason)
    if case.critical and user.role != "senior":
        raise NotAllowed("Only the on-call senior can dismiss a critical case.")
    refuse_other_ways(day, case)
    if day.approved_proposal(case):
        raise Conflict("A decision was approved for this case, so it cannot be dismissed.")
    if reason_code == "real_money":
        if case.type not in MONEY_CASES or case.movement_id is None:
            raise ClemError("That reason only fits a cash movement.", "bad_reason")
        movement = day.movement(case.movement_id)
        if movement is None:
            raise Conflict("A corrected version of this entry came, so this one cannot be counted.")
        _count_extra(day, user, case, movement, reason)
    waiting = day.pending_proposal(case)
    if waiting:
        waiting.status = "stale"
    save_feedback(day, user, case, "dismiss", "open", "dismissed", reason_code, reason)
    pipeline.session.flush()
    suggest_limits(pipeline.session, day.reference)
    move_case(pipeline.session, case, CLOSED, user.name, day.now,
              f"Dismissed. {DISMISS_REASONS[reason_code]}. {reason}")


def finish(pipeline: Pipeline, user: User, case_id: int, note: str) -> None:
    """For cases with no payment decision: say what was done about it."""
    day = pipeline.day
    case = find_open_case(day, case_id)
    if user.id != case.owner_id and user.role not in (OWNER_ROLE[case.type], "senior"):
        raise NotAllowed("Only the owner of this case can finish it.")
    if case.type not in MONEY_CASES or case.step == ACCEPTING:
        raise Conflict("This case finishes when the bank record confirms the result.")
    refuse_other_ways(day, case)
    note = need_reason(note)
    movement = day.movement(case.movement_id)
    if movement:
        case.confirming_event_id = movement.event_id
    move_case(pipeline.session, case, ACCEPTING, user.name, day.now, f"Done: {note}",
              [f"MV-{movement.id}"] if movement else [])


def accept(pipeline: Pipeline, user: User, case_id: int, note: str) -> None:
    """Close the case. This is only possible after the bank record confirms the result."""
    day = pipeline.day
    case = find_open_case(day, case_id)
    if user.id != case.owner_id and user.role not in (OWNER_ROLE[case.type], "senior"):
        raise NotAllowed("Only the owner of this case can close it.")
    healthy_feed = case.feed_id is not None and day.feeds[case.feed_id].state == "healthy"
    explained = case.type == "unusual_cash" and case.movement_id is None
    if case.step != ACCEPTING or not (case.confirming_event_id or healthy_feed or explained):
        raise Conflict("This case can close only after the bank record confirms the result.",
                       "not_confirmed")
    evidence = [f"EV-{case.confirming_event_id}"] if case.confirming_event_id else []
    move_case(pipeline.session, case, CLOSED, user.name, day.now,
              f"Result accepted. {note.strip()[:400]}".strip(), evidence)


def _count_extra(day: Day, user: User, case: Case, movement: Movement, reason: str) -> None:
    """A person says that held money is ours. It counts from now on, once."""
    extra = day.excess_left(movement) if movement.status == "matched" else movement.amount
    amount = show_money(extra, day.reference.accounts[movement.account_id].currency)
    if case.type == "overpayment" and user.role != "senior" and extra > day.setting("approval_limit"):
        raise NotAllowed(f"{amount} is above the approval limit, so only the on-call senior can count it.")
    if movement.status != "matched":
        change_status(day.session, movement, "accepted", user.name, day.now, reason)
        return
    if not extra:
        raise Conflict("No extra money is left to count.")
    movement.excess_amount -= extra
    change_status(day.session, movement, "matched", user.name, day.now, f"The extra {amount} counts. {reason}")


def answer_match(pipeline: Pipeline, user: User, match_id: int, accept_it: bool, reason: str | None = None) -> None:
    """A weak match counts as cash only after a person agrees. One answer, so a second click changes nothing."""
    need(user, "match")
    day, now = pipeline.day, pipeline.day.now
    match = next((m for m in day.suggestions if m.id == match_id), None)
    if match is None:
        raise Conflict("This suggestion was already answered.", "answered")
    if not accept_it and reason is not None:
        reason = need_reason(reason)
    movement, flow = day.movement(match.movement_id), day.flows[match.expected_id]
    match.answered_by, match.answered_at, match.answer_reason = user.name, now, (reason or "").strip()[:400]
    said = f"{match.rule}, {'accepted' if accept_it else 'rejected'} by {user.name}. {match.answer_reason}".strip()
    if not accept_it:
        day.end_suggestion(match)
        if not day.suggestions_for(movement.id):
            change_status(day.session, movement, "unexpected", user.name, now, said)
            pipeline.unexpected_cash(movement, now)
        return
    share = share_out(flow, movement.amount, day.setting("fee_limit"))
    match.amount = share.applied
    day.end_suggestion(match, "confirmed")
    change_status(day.session, movement, "matched", user.name, now, said)
    end_open_questions(day, movement, movement.event_id, f"{user.name} matched it to {flow.reference}.",
                       [f"MV-{movement.id}", f"FL-{flow.id}"], now)
    pipeline.settle(flow, movement, share, False, now)
