"""
File:    app/api/v1/checks/services/check_facts.py
Feature: Checks and report (11)
Purpose: Reads what the checks need: the day as CLEM uses it, and the same facts straight from the
         bank's messages.
Moved:   from app/checks/facts.py. Only the imports changed.
"""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select

from app.core.database import read_together
from app.models import Event, Match, Proposal
from app.worker.day import Day, signed
from app.worker.engine import read_clock


@dataclass(frozen=True)
class CheckFacts:
    day: Day
    booked: dict[int, dict]  # bank message id: what the bank really said about one movement
    matches: list[Match]
    proposals: list[Proposal]


def read_facts() -> CheckFacts:
    day = Day(None, read_together(read_clock)[0]["now"])
    booked, matches, proposals = read_together(
        lambda s: {i: p for i, p in s.execute(select(Event.id, Event.payload).where(Event.type == "cash_movement"))},
        lambda s: list(s.scalars(select(Match).where(Match.status == "confirmed").order_by(Match.id))),
        lambda s: list(s.scalars(select(Proposal).order_by(Proposal.id))),
    )
    return CheckFacts(day, booked, matches, proposals)


def bank_balances(facts: CheckFacts) -> dict[int, Decimal]:
    """Opening balance plus confirmed movements, added up from the bank's own messages. Money that is more than we
    expected is under review, so it is left out."""
    totals = defaultdict(Decimal)
    for m in facts.day.movements:
        if m.id in facts.day.carried:  # the whole entry is in the opening balance, so only what is not usable goes off
            totals[m.account_id] += facts.day.usable(m) - signed(m)
        elif facts.day.counts(m):
            said = facts.booked.get(m.event_id)
            amount = Decimal(str(said["amount"])) - m.excess_amount if said else Decimal(0)
            totals[m.account_id] += amount if m.direction == "in" else -amount
    return {a.id: facts.day.opening(a.id) + totals[a.id] for a in facts.day.reference.accounts.values()}
