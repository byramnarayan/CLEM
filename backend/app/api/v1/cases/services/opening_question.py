"""
File:    app/api/v1/cases/services/opening_question.py
Feature: Case handling (5)
Purpose: The questions about entries that CLEM holds, and what each answer does. An entry of an earlier day, or one
         whose value date is here, has this question: "Is this money already in the opening balance?"
"""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.history import move_case, record
from app.api.v1.cases.services.lifecycle import CLOSED
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.entry_check import (
    HELD_CONFLICT,
    HELD_POSSIBLE_COPY,
    HELD_PRIOR_DAY,
    HELD_REVERSAL,
    HELD_UNCLEAR,
    HELD_UNKNOWN_BANK,
    HELD_VALUE_DATE,
    WHY,
    EntryDates,
    check_entry,
)
from app.api.v1.facts.services.held_entries import HELD, NOT_COUNTED, REPLACED, REVERSAL, HeldEntry
from app.api.v1.facts.services.matching.matcher import Link, match_movements
from app.api.v1.facts.services.reversals import end_open_questions, take_back
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import show_money
from app.models import Case, Movement, MovementChange, User
from app.worker.day import Day
from app.worker.pipeline import Pipeline

QUESTION = "Is this money already in the opening balance?"
YES, NO, NOT_SURE = "yes", "no", "not_sure"
MEANING = {YES: "Yes. It is never counted", NO: "No. It is counted once", NOT_SURE: "Not sure. It stays held"}


def entry_version(session: Session, movement_id: int) -> int:
    """The number of the last change. An answer is only for the entry as the person saw it."""
    return session.scalar(select(func.max(MovementChange.id)).where(MovementChange.movement_id == movement_id)) or 0


def question_for(day: Day, case: Case) -> dict | None:
    """What a person needs to see to answer. Nothing when the case has no held entry."""
    entry = day.held_entry(case.movement_id)
    if entry is None or case.step == CLOSED:
        return None
    account = day.reference.accounts[entry.movement.account_id]
    return {"question": QUESTION, "account": account.name, "opening_balance": float(day.opening(account.id)),
            "entry": entry.shown(account)}


QUESTIONS = ("opening_differs", "payout_twice")  # only their own answer ends these cases


def refuse_other_ways(day: Day, case: Case) -> None:
    if case.type in QUESTIONS:
        raise Conflict("Answer the question of this case. Then it closes by itself.", "answer_first")
    if day.held_entry(case.movement_id):
        raise Conflict("First answer the question: is this money already in the opening balance?", "answer_first")


def answer_question(pipeline: Pipeline, user: User, case_id: int, answer: str) -> None:
    """A repeated click finds a closed case, so it changes nothing."""
    need(user, "review")
    day = pipeline.day
    case = find_open_case(day, case_id)
    if answer not in MEANING:
        raise ClemError("Please pick an answer from the list.", "bad_answer")
    if case.critical and user.role != "senior":
        raise NotAllowed("Only the on-call senior can answer for a critical case.")
    entry = day.held_entry(case.movement_id)
    if entry is None:
        raise Conflict("This case has no held entry, so there is nothing to answer.")
    account = day.reference.accounts[entry.movement.account_id]
    said = (f"{QUESTION} {MEANING[answer]}. The opening balance was "
            f"{show_money(day.opening(account.id), account.currency)}.")
    evidence = [f"MV-{entry.movement.id}"]
    if answer == NOT_SURE:
        day.set_status(entry.movement, HELD, user.name, said)
        record(day.session, case, "answered", user.name, day.now, said, evidence)
        return
    if answer == YES:
        day.stop_holding(entry, NOT_COUNTED, user.name, said)
    else:
        _add_once(day, entry, user.name, said)
    move_case(day.session, case, CLOSED, user.name, day.now, said, evidence)


MATCHED = ("confirmed", "duplicate", "overpaid")  # the usual matching gives these a place


def _add_once(day: Day, entry: HeldEntry, by: str, said: str) -> None:
    matched = entry.movement.is_reversal or _place(day, entry.movement).status in MATCHED
    day.count_held(entry, by, said, None if matched else "accepted")


def _place(day: Day, movement: Movement) -> Link:
    """Money that fits an expected receipt, or repeats an earlier credit, goes through the usual matching."""
    flows = [f for f in day.payable() if f.status != "failed"]
    earlier = [m for m in day.movements if m.status == "matched"]
    return match_movements([movement], flows, earlier, day.setting("fee_limit"), day.paid())[0]


# --- the answers about any held entry (Bank feeds, Entries) ---

IGNORE, COUNT, DATE = "ignore", "count", "date"
STAYS = (NOT_SURE, "Not sure. It stays held")
IN_OPENING = ((IGNORE, "It is in the opening balance"), (COUNT, "It is not in it. Add it once"), STAYS)
ANSWERS: dict[str, tuple[tuple[str, str], ...]] = {
    HELD_PRIOR_DAY: IN_OPENING,
    HELD_VALUE_DATE: IN_OPENING,
    HELD_UNCLEAR: ((DATE, "The bank booked it on this date"), STAYS),
    HELD_POSSIBLE_COPY: ((IGNORE, "It is the same entry"), (COUNT, "It is a separate entry"), STAYS),
    HELD_CONFLICT: ((IGNORE, "Keep the first one"), (COUNT, "Use the new one"), STAYS),
    HELD_UNKNOWN_BANK: ((COUNT, "I know this bank. Check the entry again"), (IGNORE, "Do not count it"), STAYS),
    HELD_REVERSAL: ((COUNT, "The money came back. Count it"), (IGNORE, "Do not count it"), STAYS),
}


def answers_for(day: Day, entry: HeldEntry) -> list[dict]:
    """What a person can say about this entry, with the usable cash after each answer."""
    m = entry.movement
    choices = ANSWERS.get(m.date_state, ())
    if m.date_state == HELD_VALUE_DATE and m.value_date > day.today(m.account_id):
        # It was booked today, so it is not in the opening balance. A credit cannot be used before its date.
        choices = tuple(c for c in choices if c[0] != IGNORE) if m.direction == "out" else ()
    if m.date_state == HELD_CONFLICT and not _can_replace(day, m):
        choices = tuple(c for c in choices if c[0] != COUNT)
    return [{"id": word, "label": label, "usable_after": _usable_after(day, m, word)} for word, label in choices]


def _first_version(day: Day, m: Movement) -> Movement | None:
    return next((o for o in day.movements if m.entry_key and o.entry_key == m.entry_key and o is not m), None)


def _can_replace(day: Day, m: Movement) -> bool:
    """Not when the first one is of an earlier day, is a reversal, or was reversed. Then its effect is spread out."""
    first = _first_version(day, m)
    return first is not None and not first.is_reversal and all(o.reverses_id != first.id for o in day.movements)


def _usable_after(day: Day, m: Movement, answer: str) -> float | None:
    """Nothing when CLEM must first look at the entry again."""
    def signed(movement: Movement):
        return movement.amount if movement.direction == "in" else -movement.amount
    usable = day.balance(m.account_id)
    if answer == DATE or answer == COUNT and m.is_reversal and m.date_state != HELD_REVERSAL:
        return None
    if answer == COUNT and m.date_state == HELD_CONFLICT:
        first = _first_version(day, m)
        if day.counts(first):
            usable += (signed(m) if _checked_again(day, m, m.booking_date).held is False else 0) - signed(first)
        elif m.direction == "out":
            usable += signed(m)
    elif answer == COUNT:
        place = _place(day, m)
        normal = m.date_state in (HELD_POSSIBLE_COPY, HELD_UNKNOWN_BANK)  # an unexpected credit then goes to a person
        held_again = normal and _checked_again(day, m, m.booking_date).held
        if m.direction == "in" and not m.is_reversal and place.status == "confirmed":
            adds = place.share.applied  # the rest is more than we expected, so it is held
        else:
            adds = signed(m)
        if not held_again and (m.direction == "out" or m.is_reversal or place.status == "confirmed"
                               or not normal and place.status not in MATCHED):
            usable += adds + sum(signed(o) for o in day.movements if o.reverses_id == m.id and not day.counts(o))
    return float(usable)


def _checked_again(day: Day, m: Movement, booked_on: date | None):
    account = day.reference.accounts[m.account_id]
    return check_entry(account, EntryDates(booked_at=m.booked_at, booked_on=booked_on, value_on=m.value_date), day.now)


def answer_entry(pipeline: Pipeline, user: User, movement_id: int, answer: str, reason: str, version: int,
                 booked_on: date | None) -> None:
    """One answer for one version of the entry, so a second click changes nothing."""
    day = pipeline.day
    entry = day.held_entry(movement_id)
    need(user, "review")
    if entry is None or version != entry_version(day.session, movement_id):
        raise Conflict("Someone already answered this.", "answered")
    m = entry.movement
    label = {a["id"]: a["label"] for a in answers_for(day, entry)}.get(answer)
    if label is None:
        raise ClemError("Please pick an answer from the list.", "bad_answer")
    reason = need_reason(reason)
    if answer == DATE and booked_on is None:
        raise ClemError("Please enter the booking date.", "date_needed")
    if user.role != "senior" and any(c.critical and m.account_id == c.account_id for c in day.open_cases()):
        raise NotAllowed("This account has a critical case, so only the on-call senior can answer.")
    said = f"{label}{f': {booked_on}' if answer == DATE else ''}. {reason}"
    if answer == NOT_SURE:
        day.set_status(m, HELD, user.name, said)
    elif answer == IGNORE:
        day.stop_holding(entry, NOT_COUNTED, user.name, said)
    elif m.date_state in (HELD_PRIOR_DAY, HELD_VALUE_DATE):
        _add_once(day, entry, user.name, said)
    elif m.is_reversal and m.date_state in (HELD_REVERSAL, HELD_CONFLICT):
        day.count_held(entry, user.name, said, REVERSAL)
    else:
        if m.date_state == HELD_CONFLICT:
            _drop_first(pipeline, entry, user.name, said)
        _check_again(day, entry, user.name, said, booked_on if answer == DATE else m.booking_date)
    for case in day.open_cases():
        if case.movement_id != m.id:
            continue
        if day.held_entry(m.id):
            record(day.session, case, "answered", user.name, day.now, said, [f"MV-{m.id}"])
        else:
            move_case(day.session, case, CLOSED, user.name, day.now, said, [f"MV-{m.id}"])


def _drop_first(pipeline: Pipeline, entry: HeldEntry, by: str, said: str) -> None:
    day, first = pipeline.day, _first_version(pipeline.day, entry.movement)
    why, proof = f"Replaced by MV-{entry.movement.id}. {said}", [f"MV-{entry.movement.id}", f"MV-{first.id}"]
    if day.counts(first):
        take_back(pipeline, first, first.amount * 0, why, proof, day.now)
    end_open_questions(day, first, entry.movement.event_id, why[:400], proof, day.now)
    day.set_status(first, REPLACED, by, why)
    first.counted_on = None
    day.movements = [m for m in day.movements if m is not first]
    day.session.flush()  # the database allows one live version, so the old one must go first


def _check_again(day: Day, entry: HeldEntry, by: str, said: str, booked_on: date | None) -> None:
    """The answer solves one problem. The dates still decide if the entry counts today."""
    m, result = entry.movement, _checked_again(day, entry.movement, booked_on)
    m.booking_date = result.booking_date
    if result.held:
        day.set_status(m, HELD, by, f"{said} {WHY[result.state]}.")
        m.date_state = result.state
    else:
        day.count_held(entry, by, said)
