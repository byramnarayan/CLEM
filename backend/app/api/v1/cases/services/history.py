"""
File:    app/api/v1/cases/services/history.py
Feature: Case handling (5)
Purpose: Writes the history of a case. Lines are only added, never changed.
Moved:   from app/cases/history.py. Only the imports changed.
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.api.v1.cases.services.lifecycle import check_move
from app.models import Case, CaseEvent

SYSTEM = "CLEM"


def record(session: Session, case: Case, move: str, by: str, at: datetime, text: str,
           evidence: list[str] | None = None) -> None:
    session.add(CaseEvent(case_id=case.id, move=move, by=by, at=at, text=text,
                          evidence=evidence or []))


def move_case(session: Session, case: Case, step: str, by: str, at: datetime, text: str,
              evidence: list[str] | None = None) -> None:
    check_move(case.step, step)
    case.step = step
    case.closed_at = at if step == "closed" else None
    record(session, case, step, by, at, text, evidence)
