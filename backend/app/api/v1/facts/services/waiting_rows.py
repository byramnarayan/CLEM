"""
File:    app/api/v1/facts/services/waiting_rows.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Which accounts miss rows, because CLEM could not read them safely. Only a count: these rows are never cash.
"""
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import QuarantineRow

WAITING, CORRECTED, REPLACED, DISMISSED = "waiting", "corrected", "replaced", "dismissed"
PLAN, MOVEMENTS = "expected_flows", "bank_movements"


@dataclass(frozen=True)
class MissingRows:
    plan: int
    movements: int  # money that may have moved, and that is not in the balance

    @property
    def total(self) -> int:
        return self.plan + self.movements


def read_waiting(session: Session) -> list[tuple[str, tuple[str, ...]]]:
    """The kind of each waiting row, and the codes of the accounts it may belong to. Past history is not of today."""
    return [(kind, tuple(accounts)) for kind, accounts in session.execute(
        select(QuarantineRow.kind, QuarantineRow.accounts)
        .where(QuarantineRow.state == WAITING, QuarantineRow.kind.in_((PLAN, MOVEMENTS))).order_by(QuarantineRow.id))]


def missing_rows(waiting: list[tuple[str, tuple[str, ...]]], code: str) -> MissingRows:
    found = Counter(kind for kind, accounts in waiting if code in accounts)
    return MissingRows(found[PLAN], found[MOVEMENTS])
