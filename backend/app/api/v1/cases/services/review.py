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
from app.api.v1.cases.services.roles import need
from app.api.v1.estimates.learning.services.limit_suggestions import suggest_limits
from app.api.v1.facts.services.held_entries import NOT_COUNTED, change_status
from app.core.errors import ClemError, Conflict, NotAllowed
from app.models import Case, Match, User
from app.worker.day import Day
from app.worker.pipeline import Pipeline

DISMISS_REASONS = {
    "false_alarm": "False alarm: the money is simply slower than the limit",
    "real_money": "Not a duplicate: this is separate money we can use",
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
    if day.approved_proposal(case):
        raise Conflict("A decision was approved for this case, so it cannot be dismissed.")
    if reason_code == "real_money":
        if case.type not in ("duplicate", "unusual_cash") or case.movement_id is None:
            raise ClemError("That reason only fits a cash movement.", "bad_reason")
        movement, entry = day.movement(case.movement_id), day.held_entry(case.movement_id)
        if movement is None:
            raise Conflict("A corrected version of this entry came, so this one cannot be counted.")
        if entry:
            day.count_held(entry, user.name, reason, "accepted")
        else:
            change_status(day.session, movement, "accepted", user.name, day.now, reason)
    else:
        _never_count(day, case, user, reason)
    waiting = day.pending_proposal(case)
    if waiting:
        waiting.status = "stale"
    save_feedback(day, user, case, "dismiss", "open", "dismissed", reason_code, reason)
    pipeline.session.flush()
    suggest_limits(pipeline.session, day.reference)
    move_case(pipeline.session, case, CLOSED, user.name, day.now,
              f"Dismissed. {DISMISS_REASONS[reason_code]}. {reason}")


def _never_count(day: Day, case: Case, user: User, reason: str) -> None:
    """The case was about a held entry, and a person says it must not be added to the balance."""
    entry = day.held_entry(case.movement_id)
    if entry:
        day.stop_holding(entry, NOT_COUNTED, user.name, reason)


def finish(pipeline: Pipeline, user: User, case_id: int, note: str) -> None:
    """For cases with no payment decision: say what was done about it."""
    day = pipeline.day
    case = find_open_case(day, case_id)
    if user.id != case.owner_id and user.role not in (OWNER_ROLE[case.type], "senior"):
        raise NotAllowed("Only the owner of this case can finish it.")
    if case.type not in ("duplicate", "unusual_cash") or case.step == ACCEPTING:
        raise Conflict("This case finishes when the bank record confirms the result.")
    note = need_reason(note)
    movement = day.movement(case.movement_id)
    _never_count(day, case, user, note)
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


def answer_match(pipeline: Pipeline, user: User, match_id: int, accept_it: bool) -> None:
    """A weak match counts as cash only after a person agrees."""
    need(user, "match")
    day = pipeline.day
    match = pipeline.session.get(Match, match_id)
    if match is None or match.status != "suggested":
        raise Conflict("This suggestion was already answered.")
    movement = next(m for m in day.movements if m.id == match.movement_id)
    flow = day.flows[match.expected_id]
    match.status = "confirmed" if accept_it else "rejected"
    match.rule = f"{match.rule}, {'accepted' if accept_it else 'rejected'} by {user.name}"[:120]
    if accept_it:
        change_status(day.session, movement, "matched", user.name, day.now, match.rule)
        pipeline.receive(flow, movement, min(match.amount, flow.remaining), day.now)
    else:
        change_status(day.session, movement, "unexpected", user.name, day.now, match.rule)
        pipeline.unexpected_cash(movement, day.now)
