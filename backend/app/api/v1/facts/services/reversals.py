"""
File:    app/api/v1/facts/services/reversals.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The bank undoes an earlier entry. The reversal is a new entry that is linked to the first one. The first one is
         never edited: what changes is what it may still pay for.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, func, or_, select

from app.api.v1.cases.services.funding_check import funding_taken_back
from app.api.v1.cases.services.history import SYSTEM, move_case, record
from app.api.v1.cases.services.lifecycle import ACCEPTING, CLOSED, RESOLVING
from app.api.v1.facts.services.entry_check import (
    HELD_CONFLICT,
    HELD_POSSIBLE_COPY,
    HELD_REVERSAL,
    business_date,
)
from app.api.v1.facts.services.held_entries import NOT_COUNTED, REPLACED, REVERSAL, REVERSED
from app.core.money import show_money
from app.models import Case, ExpectedFlow, Movement, ReceiptHistory
from app.worker.day import Day

NEVER_USABLE = ("suggested", "duplicate", "unexpected")


def link_reversals(pipeline, now: datetime) -> None:
    """After matching, so that a credit and its reversal in one file are handled in the right order."""
    for entry in [m for m in pipeline.day.movements if m.is_reversal and m.status == "new"]:
        first = _first_entry(pipeline.day, entry)
        if first is None:
            _not_linked(pipeline, entry, now)
            continue
        left = first.amount - _taken_back(pipeline.day, first) - entry.amount
        if left < 0:
            pipeline.day.hold(entry, HELD_CONFLICT, f"It takes back more than MV-{first.id} still has.")
            continue
        entry.reverses_id = first.id
        _undo(pipeline, entry, first, left, now)


def _first_entry(day: Day, entry: Movement) -> Movement | None:
    """The strongest reference first. Two entries that fit prove nothing, so then there is no link."""
    pool = select(Movement).where(
        Movement.account_id == entry.account_id, Movement.direction != entry.direction, Movement.is_reversal.is_(False),
        Movement.status != REPLACED, func.coalesce(Movement.date_state, "").not_in((HELD_CONFLICT, HELD_POSSIBLE_COPY)))
    for known, fits in ((entry.uetr, Movement.uetr == entry.uetr),
                        (entry.servicer_ref, Movement.servicer_ref == entry.servicer_ref),
                        (entry.end_to_end_id, (Movement.end_to_end_id == entry.end_to_end_id)
                         & (Movement.amount == entry.amount))):
        if known:
            found = list(day.session.scalars(pool.where(fits).limit(2)))
            if found:
                return found[0] if len(found) == 1 else None
    return None


def _taken_back(day: Day, first: Movement) -> Decimal:
    return day.session.scalar(select(func.coalesce(func.sum(Movement.amount), 0)).where(
        Movement.reverses_id == first.id, or_(Movement.status == REVERSAL, Movement.status == NOT_COUNTED)))


def _undo(pipeline, entry: Movement, first: Movement, left: Decimal, now: datetime) -> None:
    day, money = pipeline.day, show_money(entry.amount, day_currency(pipeline.day, entry))
    why, proof = f"Reversed by the bank: MV-{entry.id}, {money}.", [f"MV-{entry.id}", f"EV-{entry.event_id}"]
    waiting, today = day.held_entry(first.id), business_date(day.reference.accounts[entry.account_id], now)
    if waiting and not day.is_earlier_day(first) and left == 0:
        day.stop_holding(waiting, REVERSED, SYSTEM, why)
        for part in [m for m in day.movements if m.reverses_id == first.id]:
            day.leave_out(part, SYSTEM, f"It cancels MV-{first.id}, which never counted.")
        return
    day.set_status(entry, REVERSAL, SYSTEM, f"It cancels MV-{first.id}.")
    if waiting and not day.is_earlier_day(first):
        return  # a part of a held entry. Both count from the same moment
    earlier = first.counted_on is None or first.counted_on < today and not (
        day.live and first.status in NEVER_USABLE)  # a live system keeps such money until it is explained
    if waiting or earlier:
        pipeline.open_case(
            f"reversed:{entry.id}", "unusual_cash", f"The bank took back {money} of an earlier day"
            if entry.direction == "out" else f"A payment of {money} from an earlier day was returned", now,
            f"{entry.reference} cancels an entry of {first.booking_date}. The cash of today changes.", proof,
            role="treasurer", account_id=entry.account_id, movement_id=entry.id)
        return
    usable = day.counts(first)
    never_usable = first.status in NEVER_USABLE
    day.set_status(first, REVERSED if never_usable and left == 0 else first.status, SYSTEM, why)
    if entry.direction == "in":
        pipeline.open_case(
            f"reversed:{entry.id}", "unusual_cash", f"A payment of {money} was returned", now,
            f"{first.reference} left the account and the bank gave the money back. The cash counts again, and the "
            "other bank was not paid. A person must decide.", proof, role="treasurer", account_id=entry.account_id,
            movement_id=entry.id)
    elif usable:
        entry.excess_amount = min(entry.amount, day.excess_left(first))  # first the part that was never usable
        take_back(pipeline, first, left, why, proof, now)
        if entry.excess_amount and not day.excess_left(first):
            end_open_questions(day, first, entry.event_id, "The bank took the extra money back.", proof, now)
    elif left == 0:
        end_open_questions(day, first, entry.event_id, "The bank took this money back. It was never counted.",
                           proof, now)


def day_currency(day: Day, movement: Movement) -> str:
    return day.reference.accounts[movement.account_id].currency


def end_open_questions(day: Day, first: Movement, event_id: int, text: str, proof: list[str], now: datetime) -> None:
    """A credit under review is gone, so nobody has to decide about it any more."""
    for link in day.suggestions_for(first.id):
        day.end_suggestion(link)
    for case in day.open_cases():
        if case.movement_id == first.id and case.step != ACCEPTING:
            case.confirming_event_id = event_id
            move_case(day.session, case, ACCEPTING, SYSTEM, now, text, proof)


def take_back(pipeline, movement: Movement, left: Decimal, why: str, proof: list[str], now: datetime) -> None:
    """Only `left` of this movement can still pay for something. The rest of what it paid is open again."""
    day = pipeline.day
    for link in [m for m in day.matches if m.movement_id == movement.id and m.amount > left]:
        over, flow = link.amount - left, day.flows.get(link.expected_id)
        day.session.add(link)
        link.amount = left
        if left == 0:
            link.status = REVERSED
            day.matches.remove(link)
        if flow is None:
            continue
        flow.settled_amount, flow.settled_at = flow.settled_amount - over, None
        if flow.settled_amount == 0:
            flow.charge_amount = Decimal(0)
        if flow.kind == "funding" and flow.direction == "in":
            funding_taken_back(day, flow, now, why, proof)
            continue
        flow.status = "open"
        if flow.direction == "in":
            _forget_delay(pipeline, flow)
            _open_receipt_case(day, flow, why, proof, now)


def _forget_delay(pipeline, flow: ExpectedFlow) -> None:
    """The money did not stay, so this arrival says nothing about how late the bank usually is."""
    gone = pipeline.day.session.execute(delete(ReceiptHistory).where(
        ReceiptHistory.source == "observed", ReceiptHistory.counterparty_id == flow.counterparty_id,
        ReceiptHistory.due_at == flow.due_at, ReceiptHistory.amount == flow.amount))
    pipeline.history_changed = pipeline.history_changed or gone.rowcount > 0


def _open_receipt_case(day: Day, flow: ExpectedFlow, why: str, proof: list[str], now: datetime) -> None:
    """Without a case, the receipt is simply late now, and the pipeline opens one."""
    cases = [c for c in day.cases.values() if c.type == "late_receipt" and c.expected_id == flow.id]
    if cases:
        reopen(day, cases[-1], f"{why} {flow.reference} is missing again.", [*proof, f"FL-{flow.id}"], now)


def reopen(day: Day, case: Case, text: str, evidence: list[str], now: datetime) -> None:
    for link in day.payments_of(case):
        payment = day.flows.get(link.payment_id)
        if link.result == "safe" and payment and payment.status == "open":
            link.result = link.finished_at = None
    if case.step in (ACCEPTING, CLOSED):
        case.confirming_event_id = None
        move_case(day.session, case, RESOLVING, SYSTEM, now, text, evidence)
    else:
        record(day.session, case, "reversed", SYSTEM, now, text, evidence)


def _not_linked(pipeline, entry: Movement, now: datetime) -> None:
    day, money = pipeline.day, show_money(entry.amount, day_currency(pipeline.day, entry))
    if entry.direction == "in":
        day.hold(entry, HELD_REVERSAL, "The first entry was not found, so a person must check it.")
        return
    day.set_status(entry, "unexpected", SYSTEM, "The first entry was not found. The cash left, so it counts.")
    pipeline.open_case(
        f"unexpected:{entry.id}", "unusual_cash", f"The bank took back {money}, and the first entry is not known", now,
        f"{entry.reference} is a reversal, and CLEM found no single entry that it cancels. The cash left, so it "
        "counts.",
        [f"MV-{entry.id}", f"EV-{entry.event_id}"], account_id=entry.account_id, movement_id=entry.id)
