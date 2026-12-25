"""
File:    app/api/v1/facts/services/readers/event_store.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Saves each bank event once, then turns it into a movement, payment or message.
Moved:   from app/facts/events/store.py. Only the imports changed.
"""
from datetime import datetime
from decimal import Decimal
from itertools import count

from sqlalchemy.orm import Session

from app.api.v1.facts.services.entry_check import EntryDates, check_entry
from app.api.v1.facts.services.held_entries import HELD, REPLACED, HeldEntry, change_status
from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent
from app.api.v1.facts.services.readers.event_ids import NUMBERED, NewIds
from app.core.money import money
from app.models import Account, BankMessage, Event, ExpectedFlow, Movement, PaymentInstruction
from app.reference_cache import Reference

# Events that change something else, so they have no row of their own.
RECORD_ONLY = ("payment_failed",)


def save_events(session: Session, reference: Reference, ids: NewIds, known: set[tuple[str, str]],
                events: list[NormalEvent], learned_at: datetime,
                held: dict[tuple[str, str], HeldEntry] | None = None) -> list:
    """
    Adds the events to the session and returns the new facts.
    `known` holds the messages that came before. A repeated message is ignored, and the database
    also refuses it. A message that cannot be used stops the whole batch.
    `held` holds the entries that do not count. When one comes again with other values, the new version is
    checked and the old one is marked as replaced.
    """
    facts, held = [], {} if held is None else held
    for event in events:
        key = (event.source, event.message_id)
        old = held.get(key)
        if key in known and (old is None or same_values(old.payload, event.payload)):
            continue
        payload, message_id = event.payload, event.message_id
        if old:
            message_id = next(name for name in (f"{event.message_id}#{n}" for n in count(2))
                              if (event.source, name) not in known)
            payload = {**payload, "version_of": event.message_id}
        row = Event(id=ids.next(Event), source=event.source, message_id=message_id, type=event.type,
                    happened_at=event.happened_at or learned_at, learned_at=learned_at, payload=payload, raw=event.raw,
                    corrects_id=old.movement.event_id if old else None)
        fact = None if event.type in RECORD_ONLY else _fact(reference, event, row.id, learned_at)
        if fact is not None and type(fact) in NUMBERED:
            fact.id = ids.next(type(fact))
        if old:
            del held[key]
            change_status(session, old.movement, REPLACED, "CLEM", learned_at,
                          f"A corrected version came: MV-{fact.id}")
        if isinstance(fact, Movement):
            row.payload = {**payload, "booking_date": fact.booking_date and fact.booking_date.isoformat(),
                           "value_date": fact.value_date and fact.value_date.isoformat(),
                           "date_result": fact.date_state, "date_notes": fact.date_notes}
            if fact.status == HELD:
                held[key] = HeldEntry(fact, event.source, row.payload)
        known |= {key, (event.source, message_id)}
        session.add(row)
        facts.append(row if fact is None else fact)
    return facts


def same_values(saved: dict, new: dict) -> bool:
    """A saved entry also has the results of the date check, so compare only what the file says."""
    return all(saved.get(key) == value for key, value in new.items() if key != "booking_date")


def _movement(account: Account, party_id: int | None, event: NormalEvent, event_id: int, now: datetime) -> Movement:
    """Every file type comes through here, so every entry gets the same date check."""
    data, dates = event.payload, event.dates or EntryDates(booked_at=event.happened_at)
    result = check_entry(account, dates, now)
    return Movement(
        event_id=event_id, account_id=account.id, counterparty_id=party_id, direction=data["direction"],
        amount=money(data["amount"]), reference=data["reference"][:80], booked_at=dates.booked_at, received_at=now,
        booking_date=result.booking_date, value_date=result.value_date, date_state=result.state,
        date_notes=result.notes, counted_on=None if result.held else result.booking_date,
        status=HELD if result.held else counted_status(data))


def counted_status(payload: dict) -> str:
    return "unscheduled" if payload.get("unscheduled") else "new"


def _fact(reference: Reference, event: NormalEvent, event_id: int, now: datetime):
    data = event.payload
    party = reference.party_by_name.get(data.get("counterparty") or "")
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
            settled_amount=Decimal(0), status="open",
        )
    raise BadMessage(f"Unknown event type: {event.type}")
