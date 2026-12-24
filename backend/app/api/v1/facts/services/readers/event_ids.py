"""
File:    app/api/v1/facts/services/readers/event_ids.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Gives new rows their numbers before they are saved. The database is far away, so asking it
         for every number would be slow. This is safe because only one change runs at a time, and
         the database still refuses a number that is already used.
Moved:   from app/facts/events/ids.py. Only the imports changed.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Case, Event, ExpectedFlow, Movement, PaymentInstruction

NUMBERED = (Event, Movement, ExpectedFlow, PaymentInstruction, Case)


class NewIds:
    def __init__(self, last: dict[type, int]) -> None:
        self._last = last

    def next(self, table: type) -> int:
        self._last[table] += 1
        return self._last[table]


def load_ids(session: Session) -> NewIds:
    highest = select(*(select(func.coalesce(func.max(t.id), 0)).scalar_subquery() for t in NUMBERED))
    return NewIds(dict(zip(NUMBERED, session.execute(highest).one(), strict=True)))
