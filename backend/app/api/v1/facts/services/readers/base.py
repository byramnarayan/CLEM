"""
File:    app/api/v1/facts/services/readers/base.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The one format that every bank message is turned into.
Moved:   from app/facts/adapters/base.py. Only the imports changed.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from app.api.v1.facts.services.entry_check import EntryDates

NO_REFERENCE = ("NOTPROVIDED", "NONREF")  # what banks write when there is no reference


@dataclass(frozen=True)
class EntryRefs:
    """What the bank says about the identity of an entry. Only its own reference stays the same in every message."""

    status: str | None = None  # BOOK, PDNG or INFO. None means that the format has no status
    servicer_ref: str | None = None
    uetr: str | None = None
    end_to_end_id: str | None = None
    reversal: bool = False


QUIET = "statement_only"  # the type of such an event


@dataclass(frozen=True)
class StatementPage:
    """The balances of one page. `total` adds up its booked entries, money out as a minus."""

    number: str
    page: int
    last_page: bool
    intraday: bool
    opens_day: bool
    opening: Decimal | None
    closing: Decimal | None
    business_date: date | None
    total: Decimal


def real_reference(text: str | None) -> str | None:
    return None if not text or text.strip().upper() in NO_REFERENCE else text.strip()[:80]


@dataclass(frozen=True)
class NormalEvent:
    source: str
    message_id: str
    type: str  # cash_movement, payment_instruction, expected_flow, bank_message
    happened_at: datetime | None  # None when the bank gave no time
    payload: dict = field(default_factory=dict)
    raw: str | None = None
    dates: EntryDates | None = None  # for cash movements. The shared date check reads them
    refs: EntryRefs = EntryRefs()
    statement: StatementPage | None = None  # every entry of one page has the same one


def quiet_day(source: str, message: str, account: str, page: StatementPage) -> NormalEvent:
    """A statement with balances and no entries. It still proves that nothing happened."""
    return NormalEvent(source, f"{message}/0", QUIET, None, {"account": account}, statement=page)


class BadMessage(ValueError):
    """The message is missing something important, or cannot be read."""
