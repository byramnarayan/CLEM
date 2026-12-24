"""
File:    app/api/v1/cases/services/common.py
Feature: Case handling (5)
Moved:   from app/cases/actions/common.py. Only the imports changed.
"""
from app.core.errors import ClemError, Conflict, NotFound
from app.models import Case
from app.worker.day import Day


def find_case(day: Day, case_id: int) -> Case:
    case = next((c for c in day.cases.values() if c.id == case_id), None)
    if case is None:
        raise NotFound("This case")
    return case


def find_open_case(day: Day, case_id: int) -> Case:
    case = find_case(day, case_id)
    if case.step == "closed":
        raise Conflict("This case is already closed.", "closed")
    return case


def need_reason(text: str) -> str:
    text = text.strip()
    if len(text) < 3:
        raise ClemError("Please write a short reason.", "reason_needed")
    return text[:400]
