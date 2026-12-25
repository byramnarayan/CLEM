"""
File:    app/api/v1/facts/services/readers/event_store.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Saves each bank event once, then turns it into a movement, payment or message.
Moved:   from app/facts/events/store.py. Only the imports changed.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import count

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.entry_check import (
    HELD_CONFLICT,
    HELD_INFO,
    HELD_PENDING,
    HELD_POSSIBLE_COPY,
    HELD_UNKNOWN_BANK,
    WHY,
    EntryDates,
    check_entry,
)
from app.api.v1.facts.services.held_entries import HELD, REPLACED, HeldEntry, change_status
from app.api.v1.facts.services.readers.base import QUIET, BadMessage, NormalEvent
from app.api.v1.facts.services.readers.event_ids import NUMBERED, NewIds
from app.core.money import money
from app.models import Account, BankMessage, Event, ExpectedFlow, Movement, PaymentInstruction
from app.reference_cache import Reference

# Events that change something else, so they have no row of their own.
RECORD_ONLY = ("payment_failed", QUIET)


@dataclass
class KnownEntry:
    """One saved version of a bank entry: only what is needed to recognise it again."""

    id: int
    event_id: int
    source: str
    message: str  # the first message id. A corrected version keeps it
    account_id: int
    direction: str
    amount: Decimal
    booked_at: datetime | None
    booking_date: date | None
    value_date: date | None
    reference: str
    bank_status: str | None
    servicer_ref: str | None
    uetr: str | None
    end_to_end_id: str | None
    entry_key: str | None
    is_reversal: bool
    status: str
    date_state: str | None

    @property
    def usable_from(self) -> date | None:
        days = [d for d in (self.booking_date, self.value_date) if d]
        return max(days) if days else None

    @property
    def booked(self) -> bool:
        return self.bank_status in (None, "BOOK")

    @property
    def container(self) -> tuple[str, str]:
        return self.source, self.message.rsplit("/", 1)[0]

    def same_money(self, other: "KnownEntry") -> bool:
        """Another message can leave out a date or a time, so only what both of them say is compared."""
        return self.amount == other.amount and self.direction == other.direction and all(
            a is None or b is None or a == b
            for a, b in ((self.booking_date, other.booking_date), (self.usable_from, other.usable_from)))

    def same_in_full(self, other: "KnownEntry") -> bool:
        return self.same_money(other) and (self.booked_at, self.booking_date, self.value_date, self.reference,
                                           self.booked) == (other.booked_at, other.booking_date, other.value_date,
                                                            other.reference, other.booked)


COPIED = ("account_id", "direction", "amount", "booked_at", "booking_date", "value_date", "reference", "bank_status",
          "servicer_ref", "uetr", "end_to_end_id", "entry_key", "is_reversal", "status", "date_state")


class KnownEntries:
    """Has CLEM already seen this bank entry? The name of the source that a person typed does not decide it."""

    def __init__(self, rows: list[KnownEntry] | None = None) -> None:
        self.rows = rows or []

    def add(self, movement: Movement, source: str, message: str) -> KnownEntry:
        row = KnownEntry(id=movement.id, event_id=movement.event_id, source=source, message=message,
                         **{name: getattr(movement, name) for name in COPIED})
        self.rows.append(row)
        return row

    def of(self, movement_id: int) -> KnownEntry | None:
        return next((r for r in self.rows if r.id == movement_id), None)

    def versions(self, new: KnownEntry) -> list[KnownEntry]:
        """By the bank's own number. Without one, only the same line of the same message is the same entry."""
        found = [r for r in self.rows if new.entry_key and r.entry_key == new.entry_key]
        return found or [r for r in self.rows if (r.source, r.message) == (new.source, new.message)
                         and (not r.entry_key or not new.entry_key)]

    def copies(self, new: KnownEntry) -> list[KnownEntry]:
        """Entries of other messages that look the same, when one of the two has no servicer reference."""
        return [r for r in self.rows if r.status != REPLACED and r.container != new.container
                and (not r.servicer_ref or not new.servicer_ref)
                and (r.account_id, r.is_reversal) == (new.account_id, new.is_reversal) and r.same_money(new)
                and (r.booking_date is not None or not r.booked)
                and (r.uetr and r.uetr == new.uetr or r.end_to_end_id and r.end_to_end_id == new.end_to_end_id)]


def read_known(session: Session) -> KnownEntries:
    columns = [getattr(Movement, name) for name in COPIED]
    rows = session.execute(select(Movement.id, Movement.event_id, Event.source, Event.message_id,
                                  Event.payload["version_of"].astext, *columns)
                           .join(Event, Event.id == Movement.event_id).order_by(Movement.id))
    return KnownEntries([KnownEntry(number, event, source, first or message, *rest)
                         for number, event, source, message, first, *rest in rows])


def save_events(session: Session, reference: Reference, ids: NewIds, known: set[tuple[str, str]],
                events: list[NormalEvent], learned_at: datetime, held: dict[int, HeldEntry] | None = None,
                entries: KnownEntries | None = None, file_id: int | None = None) -> list:
    """
    Adds the events to the session and returns the new facts.
    `known` holds the messages that came before. A repeated message is ignored, and the database
    also refuses it. A message that cannot be used stops the whole batch.
    `held` holds the entries that do not count, and `entries` holds every entry that was seen before.
    """
    facts, held, entries = [], {} if held is None else held, KnownEntries() if entries is None else entries
    for event in events:
        key = (event.source, event.message_id)
        if event.type != "cash_movement":
            if key in known:
                continue
            row = _event(ids, event, event.message_id, learned_at, file_id)
            fact = None if event.type in RECORD_ONLY else _fact(reference, event, row.id, learned_at)
            if fact is not None and type(fact) in NUMBERED:
                fact.id = ids.next(type(fact))
        else:
            row, fact = _entry(session, reference, ids, known, event, learned_at, held, entries, file_id)
            if row is None:
                continue
        known |= {key, (event.source, row.message_id)}
        session.add(row)
        if fact is not None or event.type in RECORD_ONLY:
            facts.append(row if fact is None else fact)
    return facts


def _event(ids: NewIds, event: NormalEvent, message_id: str, learned_at: datetime, file_id: int | None) -> Event:
    return Event(id=ids.next(Event), source=event.source, message_id=message_id, type=event.type, file_id=file_id,
                 happened_at=event.happened_at or learned_at, learned_at=learned_at, payload=event.payload,
                 raw=event.raw)


def _entry(session: Session, reference: Reference, ids: NewIds, known: set[tuple[str, str]], event: NormalEvent,
           now: datetime, held: dict[int, HeldEntry], entries: KnownEntries,
           file_id: int | None) -> tuple[Event | None, Movement | None]:
    """A new entry, a new version of a held one, a copy without a movement, or nothing when all of it is known."""
    movement = _fact(reference, event, 0, now)
    new = KnownEntries().add(movement, event.source, event.message_id)
    versions, message_is_known = entries.versions(new), (event.source, event.message_id) in known
    live = next((r for r in reversed(versions) if r.status != REPLACED and r.date_state != HELD_CONFLICT), None)
    copies = [] if versions or movement.date_state in (HELD_PENDING, HELD_INFO) else entries.copies(new)
    if len(copies) == 1 and copies[0].id in held and not copies[0].booked:
        live, copies = copies[0], []  # the bank has now booked what it announced before
    if live and _nothing_new(new, live, versions, held):
        if message_is_known:
            return None, None
        row = _event(ids, event, event.message_id, now, file_id)
        row.copy_of_id = live.event_id
        return row, None

    message_id = event.message_id
    if message_is_known:
        message_id = next(name for name in (f"{event.message_id}#{n}" for n in count(2))
                          if (event.source, name) not in known)
    row, movement.id = _event(ids, event, message_id, now, file_id), ids.next(Movement)
    movement.event_id = row.id
    if live and live.id in held:
        old = held.pop(live.id)
        change_status(session, old.movement, REPLACED, "CLEM", now, f"A corrected version came: MV-{movement.id}")
        live.status, row.corrects_id = REPLACED, live.event_id
        session.flush()  # the database allows one live version, so the old one must go first
    elif live:
        _hold(movement, HELD_CONFLICT, f"MV-{live.id} already counts with other values")
        row.corrects_id = live.event_id
    elif copies:
        _hold(movement, HELD_POSSIBLE_COPY, f"looks like MV-{copies[-1].id}")
    row.payload = {**event.payload, **({"version_of": event.message_id} if message_is_known else {}),
                   "booking_date": movement.booking_date and movement.booking_date.isoformat(),
                   "value_date": movement.value_date and movement.value_date.isoformat(),
                   "date_result": movement.date_state, "date_notes": movement.date_notes}
    if movement.status == HELD:
        held[movement.id] = HeldEntry(movement, event.source, row.payload)
    entries.add(movement, event.source, event.message_id)
    return row, movement


def _nothing_new(new: KnownEntry, live: KnownEntry, versions: list[KnownEntry], held: dict[int, HeldEntry]) -> bool:
    if live.id in held and new.booked:  # it does not count yet, so every correction matters
        return any(r.same_in_full(new) for r in versions)
    if live.booked and not new.booked:
        return True  # an older report. The bank has booked it since
    return any(r.same_money(new) and r.booked == new.booked for r in versions)


def _hold(movement: Movement, state: str, note: str) -> None:
    movement.status, movement.date_state, movement.counted_on = HELD, state, None
    movement.date_notes = [*movement.date_notes, note]


def same_values(saved: dict, new: dict) -> bool:
    """A saved entry also has the results of the date check, so compare only what the file says."""
    return all(saved.get(key) == value for key, value in new.items() if key != "booking_date")


def _movement(account: Account, party_id: int | None, event: NormalEvent, event_id: int, now: datetime) -> Movement:
    """Every file type comes through here, so every entry gets the same date check."""
    data, dates = event.payload, event.dates or EntryDates(booked_at=event.happened_at)
    refs = event.refs
    result = check_entry(account, dates, now, refs.status)
    mark = "R" if refs.reversal else "E"  # a reversal may carry the number of the entry that it cancels
    # The word "unscheduled" is free text of the bank. It counts only where unscheduled cash is normal.
    usual = data.get("unscheduled") and account.has_unscheduled and not refs.reversal
    movement = Movement(
        event_id=event_id, account_id=account.id, counterparty_id=party_id, direction=data["direction"],
        amount=money(data["amount"]), excess_amount=Decimal(0), reference=data["reference"][:80],
        booked_at=dates.booked_at, received_at=now,
        booking_date=result.booking_date, value_date=result.value_date, date_state=result.state,
        date_notes=result.notes, counted_on=None if result.held else result.booking_date,
        status=HELD if result.held else "unscheduled" if usual else "new", bank_status=refs.status,
        servicer_ref=refs.servicer_ref, uetr=refs.uetr, end_to_end_id=refs.end_to_end_id, is_reversal=refs.reversal,
        entry_key=f"{account.code}|{refs.servicer_ref}|{mark}" if refs.servicer_ref else None)
    if data.get("counterparty") and party_id is None and movement.status == "new" and not refs.reversal:
        _hold(movement, HELD_UNKNOWN_BANK, WHY[HELD_UNKNOWN_BANK])  # a person looks at it. It is never guessed
    return movement


def counted_status(payload: dict, account: Account, movement: Movement) -> str:
    """The status of a held entry when it starts to count."""
    usual = payload.get("unscheduled") and account.has_unscheduled and not movement.is_reversal
    return "unscheduled" if usual else "new"


def _fact(reference: Reference, event: NormalEvent, event_id: int, now: datetime):
    data = event.payload
    party = reference.party(data.get("counterparty"))
    party_id = party.id if party else None
    if event.type == "bank_message":
        return BankMessage(event_id=event_id, counterparty_id=party_id, text=data["text"][:4000],
                           received_at=event.happened_at)

    account = reference.account_by_code.get(data.get("account") or "")
    if account is None:
        raise BadMessage(f"Unknown account: {data.get('account')}")
    if data.get("currency") != account.currency:
        raise BadMessage(f"{account.name} is in {account.currency}, not {data.get('currency')}.")

    if event.type == "cash_movement":
        return _movement(account, party_id, event, event_id, now)
    if event.type == "payment_instruction":
        return PaymentInstruction(
            event_id=event_id, account_id=account.id, counterparty_id=party_id,
            amount=money(data["amount"]), reference=data["reference"][:80],
            release_at=datetime.fromisoformat(data["release_at"]),
            status="new",
            hard_deadline=bool(data.get("hard_deadline")),
        )
    if event.type == "expected_flow":
        if party is None:
            raise BadMessage("The counterparty of expected cash must be known.")
        charge = data.get("late_charge")
        return ExpectedFlow(
            reference=data["reference"], account_id=account.id, counterparty_id=party.id,
            direction=data["direction"], kind=data["kind"], amount=money(data["amount"]),
            due_at=datetime.fromisoformat(data["due_at"]),
            hard_deadline=bool(data.get("hard_deadline")),
            late_charge=None if charge is None else money(charge),
            settled_amount=Decimal(0), charge_amount=Decimal(0), status="open", uetr=data.get("uetr"),
        )
    raise BadMessage(f"Unknown event type: {event.type}")
