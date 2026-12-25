"""
File:    app/api/v1/cases/services/opening_question.py
Feature: Case handling (5)
Purpose: An entry was held for its value date, and that date is here. Only this question decides about the entry:
         "Is this money already in the opening balance?"
"""
from app.api.v1.cases.services.common import find_open_case
from app.api.v1.cases.services.history import move_case, record
from app.api.v1.cases.services.lifecycle import CLOSED
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.held_entries import HELD, NOT_COUNTED, HeldEntry, change_status
from app.api.v1.facts.services.matching.matcher import match_movements
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import show_money
from app.models import Case, User
from app.worker.day import Day
from app.worker.pipeline import Pipeline

QUESTION = "Is this money already in the opening balance?"
YES, NO, NOT_SURE = "yes", "no", "not_sure"
MEANING = {YES: "Yes. It is never counted", NO: "No. It is counted once", NOT_SURE: "Not sure. It stays held"}


def question_for(day: Day, case: Case) -> dict | None:
    """What a person needs to see to answer. Nothing when the case has no held entry."""
    entry = day.held_entry(case.movement_id)
    if entry is None or case.step == CLOSED:
        return None
    account = day.reference.accounts[entry.movement.account_id]
    return {"question": QUESTION, "account": account.name, "opening_balance": float(account.opening_balance),
            "entry": entry.shown(account)}


def refuse_other_ways(day: Day, case: Case) -> None:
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
            f"{show_money(account.opening_balance, account.currency)}.")
    evidence = [f"MV-{entry.movement.id}"]
    if answer == NOT_SURE:
        change_status(day.session, entry.movement, HELD, user.name, day.now, said)
        record(day.session, case, "answered", user.name, day.now, said, evidence)
        return
    if answer == YES:
        day.stop_holding(entry, NOT_COUNTED, user.name, said)
    else:
        day.count_held(entry, user.name, said, None if _has_a_place(day, entry) else "accepted")
    move_case(day.session, case, CLOSED, user.name, day.now, said, evidence)


def _has_a_place(day: Day, entry: HeldEntry) -> bool:
    """Money that fits an expected receipt, or repeats an earlier credit, goes through the usual matching."""
    flows = [f for f in day.flows.values() if f.status in ("open", "settled")]
    earlier = [m for m in day.movements if m.status == "matched"]
    return any(link.status in ("confirmed", "duplicate") for link in match_movements([entry.movement], flows, earlier))
