"""
File:    app/api/v1/facts/services/entry_list.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The list of bank entries with its filters, and everything CLEM knows about one entry.
"""
from datetime import date

from sqlalchemy import ColumnElement, Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.api.v1.cases.services.opening_question import answers_for, entry_version
from app.api.v1.cases.services.roles import may
from app.api.v1.facts.schemas import EntryFilters
from app.api.v1.facts.services.entry_check import (
    HELD_CONFLICT,
    HELD_POSSIBLE_COPY,
    HELD_PRIOR_DAY,
    HELD_REVERSAL,
    HELD_UNCLEAR,
    HELD_UNKNOWN_BANK,
    HELD_VALUE_DATE,
    WHY,
    business_date,
)
from app.api.v1.facts.services.held_entries import HELD, NOT_COUNTED, REPLACED, REVERSAL, REVERSED
from app.core.database import read_together
from app.core.errors import NotFound
from app.models import Account, Counterparty, Event, ExpectedFlow, Match, Movement, MovementChange, User
from app.reference_cache import reference_cache
from app.worker.day import USABLE_IN, Day
from app.worker.engine import read_clock

ASKED = (HELD_UNKNOWN_BANK, HELD_PRIOR_DAY, HELD_UNCLEAR, HELD_POSSIBLE_COPY, HELD_CONFLICT, HELD_REVERSAL)
REVIEW = ("suggested", "duplicate", "unexpected")
LONGEST_RAW = 20_000  # characters of the original message that are shown
Original = aliased(Movement)
Undo = aliased(Movement)
Copy = aliased(Event)


def _excess_left() -> ColumnElement:
    """The part under review that the bank did not take back yet."""
    gone = select(func.coalesce(func.sum(Undo.excess_amount), 0)).where(Undo.reverses_id == Movement.id)
    return Movement.excess_amount - gone.correlate(Movement).scalar_subquery()


def _state(name: str, today) -> ColumnElement[bool]:
    held = Movement.status == HELD
    undone = exists().where(Undo.reverses_id == Movement.id)
    left_out = Movement.status.in_((HELD, REPLACED, NOT_COUNTED, REVERSED))
    first_counts = exists().where(Original.id == Movement.reverses_id, Original.direction == "in",
                                  Original.status.in_((*REVIEW, HELD, REVERSED)))
    return {
        "all": Movement.status != REPLACED,  # an older version is shown with the entry that took its place
        "counted": and_(~left_out, or_(Movement.direction == "out", Movement.status.in_((*USABLE_IN, REVERSAL))),
                        ~and_(Movement.status == REVERSAL, first_counts)),
        # The same entries as the figure "Under review" of today.
        "under_review": and_(Movement.direction == "in", or_(
            and_(Movement.status.in_(REVIEW), Movement.counted_on == today),
            and_(Movement.status == "matched", Movement.counted_on == today, _excess_left() > 0),
            and_(held, Movement.date_state.in_((HELD_VALUE_DATE, HELD_REVERSAL, HELD_UNKNOWN_BANK)),
                 Movement.booking_date == today))),
        "needs_answer": and_(held, or_(Movement.date_state.in_(ASKED), and_(
            Movement.date_state == HELD_VALUE_DATE,
            or_(Movement.value_date <= today, Movement.direction == "out")))),
        "held": held,
        "reversed": and_(Movement.status != REPLACED, or_(Movement.is_reversal, undone)),
        "copies": and_(Movement.status != REPLACED, or_(Movement.date_state == HELD_POSSIBLE_COPY, exists().where(
            Copy.copy_of_id == Movement.event_id))),
        "not_counted": Movement.status.in_((NOT_COUNTED, REVERSED)),
    }[name]


def _today(session: Session) -> date | ColumnElement:
    """The business day of the account of each entry. Most accounts use CLEM's own day."""
    now = read_clock(session)["now"]
    usual = business_date(None, now)
    others = [(Movement.account_id == a.id, day) for a in reference_cache.get(session).accounts.values()
              if (day := business_date(a, now)) != usual]
    return case(*others, else_=usual) if others else usual


def _rows() -> Select:
    return (select(Movement, Account, Counterparty.name, Event.source).join(Account, Account.id == Movement.account_id)
            .join(Event, Event.id == Movement.event_id)
            .outerjoin(Counterparty, Counterparty.id == Movement.counterparty_id))


def list_entries(session: Session, f: EntryFilters) -> dict:
    query = _rows().where(_state(f.state, _today(session)))
    if words := f.search.strip():
        searched = (Movement.reference, Movement.servicer_ref, Counterparty.name, Account.correspondent)
        query = query.where(or_(*(column.icontains(words, autoescape=True) for column in searched)))
    if f.account:
        query = query.where(Account.code == f.account)
    if f.direction:
        query = query.where(Movement.direction == f.direction)
    if f.min_amount is not None:
        query = query.where(Movement.amount >= f.min_amount)
    if f.max_amount is not None:
        query = query.where(Movement.amount <= f.max_amount)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    column = Movement.amount if "amount" in f.sort else func.coalesce(Movement.booked_at, Movement.received_at)
    order = (column.desc(), Movement.id.desc()) if f.sort.startswith("-") else (column, Movement.id)
    found = session.execute(query.order_by(*order).limit(f.page_size).offset((f.page - 1) * f.page_size))
    rows = [_shown(*row) for row in found]
    links = matches_of(session, [r["id"] for r in rows])
    return {"entries": [{**r, "matches": links.get(r["id"], [])} for r in rows], "total": total, "page": f.page,
            "page_size": f.page_size}


def _shown(m: Movement, account: Account, bank: str | None, source: str) -> dict:
    return {
        "id": m.id, "time": m.booked_at or m.received_at, "account": account.name, "account_code": account.code,
        "currency": account.currency, "bank": bank, "direction": m.direction, "amount": float(m.amount),
        "reference": m.reference, "servicer_ref": m.servicer_ref, "status": m.status, "is_reversal": m.is_reversal,
        "excess": 0.0 if m.is_reversal else float(m.excess_amount),
        "reason": m.date_state if m.status == HELD else None,
        "why": WHY.get(m.date_state) if m.status == HELD else None, "source": source}


def matches_of(session: Session, movement_ids: list[int]) -> dict[int, list[dict]]:
    """Which rule linked each entry to which expected payment, and how much of the entry belongs there."""
    found: dict[int, list[dict]] = {}
    rows = session.execute(select(Match, ExpectedFlow).join(ExpectedFlow, ExpectedFlow.id == Match.expected_id)
                           .where(Match.movement_id.in_(movement_ids)).order_by(Match.id)) if movement_ids else []
    for match, flow in rows:
        found.setdefault(match.movement_id, []).append({
            "id": match.id, "expected": flow.reference, "expected_amount": float(flow.amount), "due_at": flow.due_at,
            "rule": match.rule, "rule_code": match.rule_code, "reason": match.reason, "amount": float(match.amount),
            "charge": float(flow.charge_amount), "status": match.status, "answered_by": match.answered_by,
            "answer_reason": match.answer_reason})
    return found


def show_entry(day: Day, user: User, entry_id: int) -> dict:
    return read_together(lambda session: _entry(session, day, user, entry_id))[0]


def _entry(session: Session, day: Day, user: User, entry_id: int) -> dict:
    row = session.execute(_rows().where(Movement.id == entry_id)).first()
    if row is None:
        raise NotFound("This entry")
    m, event = row[0], session.get(Event, row[0].event_id)

    def some(*rules) -> list[dict]:
        return [_shown(*r) for r in session.execute(_rows().where(*rules).order_by(Movement.id))]
    first_message = event.payload.get("version_of", event.message_id)
    same_line = and_(Event.source == event.source,
                     or_(Event.message_id == first_message, Event.payload["version_of"].astext == first_message))
    same_entry = or_(same_line, Movement.entry_key == m.entry_key) if m.entry_key else same_line
    versions = some(Movement.id != m.id, same_entry)
    history = session.scalars(
        select(MovementChange).where(MovementChange.movement_id == m.id).order_by(MovementChange.id))
    copies = session.execute(select(Event.source, Event.message_id, Event.learned_at)
                             .where(Event.copy_of_id == m.event_id).order_by(Event.id))
    held, links = day.held_entry(m.id), matches_of(session, [m.id]).get(m.id, [])
    return {
        **_shown(*row), "matches": links, "excess": float(day.excess_left(m)) if not m.is_reversal else 0.0,
        "applied": sum(link["amount"] for link in links if link["status"] == "confirmed"),
        "may_match": may(user, "match"), "booked_at": m.booked_at, "booking_date": m.booking_date,
        "value_date": m.value_date, "received_at": m.received_at, "counted_on": m.counted_on,
        "notes": m.date_notes, "bank_status": m.bank_status,
        "uetr": m.uetr, "end_to_end_id": m.end_to_end_id, "message_id": event.message_id, "versions": versions,
        "reverses": next(iter(some(Movement.id == m.reverses_id)), None) if m.reverses_id else None,
        "reversed_by": some(Movement.reverses_id == m.id),
        "copies": [{"source": s, "message_id": i, "learned_at": at} for s, i, at in copies],
        "history": [{"at": h.at, "by": h.by, "from": h.old_status, "to": h.new_status, "reason": h.reason}
                    for h in history],
        "raw": (event.raw or "")[:LONGEST_RAW], "raw_is_cut": len(event.raw or "") > LONGEST_RAW,
        "version": entry_version(session, m.id), "usable_now": float(day.balance(m.account_id)),
        "answers": answers_for(day, held) if held else [], "may_answer": may(user, "review")}
