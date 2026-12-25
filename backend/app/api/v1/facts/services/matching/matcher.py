"""
File:    app/api/v1/facts/services/matching/matcher.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Links money that moved to money we expected, and says how much of it belongs there. The rules run in order, and
         the first one that fits applies. Weak rules only suggest: a person must agree before the money counts.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from itertools import combinations

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.matching.references import clean, is_shortened
from app.core.money import exact_money
from app.models import ExpectedFlow, Movement

CLOSE_IN_TIME = timedelta(hours=4)
MOST_PARTS = 3  # credits that together pay one receipt

RULES = {  # code: the words that people see
    "uetr": "same UETR",
    "reference": "exact reference",
    "clean_reference": "same reference, written in another way",
    "bank_charge": "same reference, less a bank charge",
    "ids_disagree": "the UETR and the reference point to different payments",
    "short_reference": "shortened reference, same bank and amount",
    "parts": "several credits add up to one expected amount",
    "bank_amount_time": "same bank and amount, close in time",
    "repeat": "same reference and amount again",
    "already_paid": "already received in full",
    "unknown": "no expected cash found",
}


@dataclass(frozen=True)
class Share:
    """How one credit is divided over the receipt that it pays."""

    applied: Decimal
    charge: Decimal = Decimal(0)  # what is still missing, when it is only a bank fee
    excess: Decimal = Decimal(0)  # more than we expected. Never usable before a person answers


@dataclass(frozen=True)
class Link:
    movement: Movement
    expected: ExpectedFlow | None
    rule_code: str
    # confirmed: the applied part counts as cash. suggested: a person must agree first.
    status: str  # confirmed, suggested, duplicate, overpaid, unexpected
    share: Share
    repeats: bool = False  # the excess equals an earlier credit for the same receipt
    reason: str = ""

    @property
    def rule(self) -> str:
        return RULES[self.rule_code]


def share_out(flow: ExpectedFlow, amount: Decimal, fee_limit: Decimal, left: Decimal | None = None) -> Share:
    """`left` is what the receipt still waits for. The missing part of an earlier bank charge can also still come."""
    left = flow.remaining if left is None else left
    if flow.direction == "out":
        return Share(min(amount, left))  # money out always leaves the balance in full
    charge = flow.charge_amount or Decimal(0)
    if left <= 0 and amount <= charge:
        return Share(amount, charge - amount)
    applied = min(amount, left)
    missing = left - applied
    if 0 < missing <= fee_limit and missing < flow.amount - missing and flow.kind != "funding":
        return Share(applied, missing)
    return Share(applied, charge, amount - applied)


def match_movements(new: Iterable[Movement], flows: list[ExpectedFlow], earlier: list[Movement],
                    fee_limit: Decimal = Decimal(0), paid: dict[int, list[Decimal]] | None = None,
                    loose: Iterable[Movement] = ()) -> list[Link]:
    """
    earlier: today's movements that are already matched, to spot repeats.
    paid: the credits that each expected flow already got.
    loose: credits that fitted nothing before. A new credit can complete them.
    """
    links: list[Link] = []
    seen, unmatched = list(earlier), []
    paid = {number: list(amounts) for number, amounts in (paid or {}).items()}
    left = {flow.id: flow.remaining for flow in flows}

    for movement in sorted(new, key=lambda m: (m.seen_at, m.id)):
        rule, found = _strong(movement, flows)
        if len(found) > 1:
            links += [_suggest(movement, flow, rule, min(movement.amount, left[flow.id])) for flow in found]
            continue
        if not found:
            if _is_repeat(movement, seen):
                links.append(Link(movement, None, "repeat", "duplicate", Share(Decimal(0), excess=movement.amount)))
            else:
                unmatched.append(movement)
            continue
        flow = found[0]
        share = share_out(flow, movement.amount, fee_limit, left[flow.id])
        before = paid.setdefault(flow.id, [])
        if share.applied == 0:
            again = flow.direction == "out" or movement.amount in before or not before
            links.append(Link(movement, flow, "already_paid", "duplicate" if again else "overpaid", share))
            continue
        if share.charge and share.charge != (flow.charge_amount or 0) and left[flow.id] > 0:
            rule = "bank_charge"
        links.append(Link(movement, flow, rule, "confirmed", share, share.excess in before,
                          _why(movement, flow, rule, share)))
        left[flow.id] = max(left[flow.id] - share.applied - share.charge, Decimal(0))
        before.append(movement.amount)
        seen.append(movement)

    return links + _weak(unmatched, flows, left, list(loose))


def _strong(movement: Movement, flows: list[ExpectedFlow]) -> tuple[str, list[ExpectedFlow]]:
    """The payments that this entry names. More than one means that only a person can choose."""
    here = [f for f in flows if f.account_id == movement.account_id and f.direction == movement.direction]
    name = clean(movement.reference)
    by_uetr = [f for f in here if movement.uetr and f.uetr and f.uetr.lower() == movement.uetr.lower()]
    exact = [f for f in here if name and f.reference == movement.reference]
    by_name = exact or [f for f in here if name and clean(f.reference) == name]
    if by_uetr:
        others = [f for f in by_name if f not in by_uetr]
        return ("ids_disagree", [*by_uetr, *others]) if others else ("uetr", by_uetr)
    return "reference" if exact else "clean_reference", by_name


def _is_repeat(movement: Movement, seen: list[Movement]) -> bool:
    return bool(clean(movement.reference)) and any(
        m.reference == movement.reference and m.amount == movement.amount
        and m.account_id == movement.account_id and m.direction == movement.direction
        for m in seen
    )


def _weak(unmatched: list[Movement], flows: list[ExpectedFlow], left: dict[int, Decimal],
          loose: list[Movement]) -> list[Link]:
    """Possible answers. When more than one fits, all are shown and none is chosen."""
    links: list[Link] = []
    # Only its own reference proves a loan that came late.
    waiting = [f for f in sorted(flows, key=lambda f: (f.due_at, f.id)) if left[f.id] > 0 and f.status != "failed"]
    single: set[int] = set()
    for movement in unmatched:
        name = clean(movement.reference)
        fits = [f for f in waiting if _same_place(movement, f) and movement.amount == left[f.id]]
        short = [f for f in fits if is_shortened(name, clean(f.reference))]
        near = [f for f in fits if _close_in_time(movement, f)]
        rule, found = ("short_reference", short) if short else ("bank_amount_time", near)
        links += [_suggest(movement, flow, rule, movement.amount) for flow in found]
        single |= {movement.id} if found else set()
    fresh = [m for m in unmatched if m.id not in single]
    for flow in waiting:
        group = _parts([*fresh, *loose], flow, left[flow.id], {m.id for m in fresh})
        links += [_suggest(movement, flow, "parts", movement.amount) for movement in group]
        fresh = [m for m in fresh if m not in group]
        loose = [m for m in loose if m not in group]
    return links + [Link(m, None, "unknown", "unexpected", Share(Decimal(0), excess=m.amount)) for m in fresh]


def _parts(credits: list[Movement], flow: ExpectedFlow, left: Decimal, fresh: set[int]) -> tuple[Movement, ...]:
    """Two or three credits that add up exactly. At least one of them is new."""
    near = [m for m in credits if _same_place(m, flow) and _close_in_time(m, flow)][:8]
    return next((g for size in range(2, MOST_PARTS + 1) for g in combinations(near, size)
                 if sum(m.amount for m in g) == left and any(m.id in fresh for m in g)), ())


def _same_place(movement: Movement, flow: ExpectedFlow) -> bool:
    return (movement.account_id, movement.direction, movement.counterparty_id) == \
        (flow.account_id, flow.direction, flow.counterparty_id)


def _close_in_time(movement: Movement, flow: ExpectedFlow) -> bool:
    """Without a booking time, only the dates are compared."""
    if movement.booked_at is None:
        # This only suggests, so the day of CLEM is close enough for an account with another calendar.
        return movement.booking_date == business_date(None, flow.due_at)
    return abs(movement.booked_at - flow.due_at) <= CLOSE_IN_TIME


def _suggest(movement: Movement, flow: ExpectedFlow, rule: str, amount: Decimal) -> Link:
    share = Share(amount)
    return Link(movement, flow, rule, "suggested", share, reason=_why(movement, flow, rule, share))


def _why(movement: Movement, flow: ExpectedFlow, rule: str, share: Share) -> str:
    """The facts behind the match. A percentage here would be made up, so there is none."""
    words = [f"{RULES[rule][0].upper()}{RULES[rule][1:]}: {movement.reference or 'no reference'} and {flow.reference}.",
             f"{exact_money(share.applied)} of {exact_money(movement.amount)} belongs to it."]
    if share.charge and rule == "bank_charge":
        words.append(f"{exact_money(share.charge)} is a bank charge.")
    if share.excess:
        words.append(f"{exact_money(share.excess)} is more than expected, so it is held.")
    return " ".join(words)
