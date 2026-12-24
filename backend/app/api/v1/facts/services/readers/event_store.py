"""
File:    app/api/v1/facts/services/readers/event_store.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Saves each bank event once, then turns it into a movement, payment or message.
Moved:   from app/facts/events/store.py. Only the imports changed.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent
from app.api.v1.facts.services.readers.event_ids import NUMBERED, NewIds
from app.core.money import money
from app.models import BankMessage, Event, ExpectedFlow, Movement, PaymentInstruction
from app.reference_cache import Reference

# Events that change something else, so they have no row of their own.
RECORD_ONLY = ("payment_failed",)


def save_events(session: Session, reference: Reference, ids: NewIds, known: set[tuple[str, str]],
                events: list[NormalEvent], learned_at: datetime) -> list:
    """
    Adds the events to the session and returns the new facts.
    `known` holds the messages that came before. A repeated message is ignored, and the database
    also refuses it. A message that cannot be used stops the whole batch.
    """
    facts = []
    for event in events:
        key = (event.source, event.message_id)
        if key in known:
            continue
        row = Event(id=ids.next(Event), source=event.source, message_id=event.message_id, type=event.type,
                    happened_at=event.happened_at, learned_at=learned_at, payload=event.payload, raw=event.raw)
        fact = None if event.type in RECORD_ONLY else _fact(reference, event, row.id)
        if fact is not None and type(fact) in NUMBERED:
            fact.id = ids.next(type(fact))
        known.add(key)
        session.add(row)
        facts.append(row if fact is None else fact)
    return facts


def _fact(reference: Reference, event: NormalEvent, event_id: int):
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
        return Movement(
            event_id=event_id, account_id=account.id, counterparty_id=party_id,
            direction=data["direction"], amount=money(data["amount"]),
            reference=data["reference"][:80], booked_at=event.happened_at,
            status="unscheduled" if data.get("unscheduled") else "new",
        )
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
