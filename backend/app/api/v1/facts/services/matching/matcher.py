"""
File:    app/api/v1/facts/services/matching/matcher.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Links money that moved to money we expected. Strong rules first, weak rules last.
Moved:   from app/facts/matching/matcher.py. Only the imports changed.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from itertools import combinations

from app.api.v1.facts.services.entry_check import business_date
from app.models import ExpectedFlow, Movement

CLOSE_IN_TIME = timedelta(hours=4)


@dataclass(frozen=True)
class Link:
    movement: Movement
    expected: ExpectedFlow | None
    rule: str
    # confirmed: counts as cash received. suggested: a person must agree first.
    status: str  # confirmed, suggested, duplicate, unexpected
    amount: Decimal


def match_movements(new: Iterable[Movement], open_flows: list[ExpectedFlow],
                    earlier: list[Movement]) -> list[Link]:
    """`earlier` holds today's movements that are already matched, to spot duplicates."""
    links: list[Link] = []
    seen = list(earlier)
    left = {flow.id: flow.remaining for flow in open_flows}
    waiting = sorted(new, key=lambda m: (m.seen_at, m.id))
    unmatched: list[Movement] = []

    for movement in waiting:
        flow = _same_reference(movement, open_flows)
        if flow is None and _is_repeat(movement, seen):
            links.append(Link(movement, None, "same reference and amount again", "duplicate",
                              movement.amount))
            continue
        if flow is not None and left[flow.id] <= 0:
            links.append(Link(movement, flow, "already received in full", "duplicate",
                              movement.amount))
            continue
        if flow is not None:
            used = min(movement.amount, left[flow.id])
            left[flow.id] -= used
            links.append(Link(movement, flow, "exact reference", "confirmed", used))
            seen.append(movement)
        else:
            unmatched.append(movement)

    for group, flow in _groups(unmatched, open_flows, left):
        rule = ("same bank and amount, close in time" if len(group) == 1
                else "several credits add up to one expected amount")
        for movement in group:
            links.append(Link(movement, flow, rule, "suggested", movement.amount))
            unmatched.remove(movement)

    links += [Link(m, None, "no expected cash found", "unexpected", m.amount) for m in unmatched]
    return links


def _same_reference(movement: Movement, flows: list[ExpectedFlow]) -> ExpectedFlow | None:
    return next(
        (f for f in flows if f.reference == movement.reference
         and f.account_id == movement.account_id and f.direction == movement.direction),
        None,
    )


def _is_repeat(movement: Movement, seen: list[Movement]) -> bool:
    return any(
        m.reference == movement.reference and m.amount == movement.amount
        and m.account_id == movement.account_id and m.direction == movement.direction
        for m in seen
    )


def _close_in_time(movement: Movement, flow: ExpectedFlow) -> bool:
    """Without a booking time, only the dates are compared."""
    if movement.booked_at is None:
        return movement.booking_date == business_date(None, flow.due_at)
    return abs(movement.booked_at - flow.due_at) <= CLOSE_IN_TIME


def _groups(unmatched: list[Movement], flows: list[ExpectedFlow], left: dict[int, Decimal]):
    """Weak matches: one movement, then up to three that add up to the expected amount."""
    used: set[int] = set()
    for flow in sorted(flows, key=lambda f: f.due_at):
        if left[flow.id] <= 0 or flow.status == "failed":  # only its own reference proves a loan that came late
            continue
        near = [
            m for m in unmatched
            if m.id not in used and m.account_id == flow.account_id
            and m.direction == flow.direction and m.counterparty_id == flow.counterparty_id
            and _close_in_time(m, flow)
        ][:8]
        for size in (1, 2, 3):
            group = next((g for g in combinations(near, size)
                          if sum(m.amount for m in g) == left[flow.id]), None)
            if group:
                used.update(m.id for m in group)
                yield list(group), flow
                break
