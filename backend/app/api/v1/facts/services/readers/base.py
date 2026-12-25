"""
File:    app/api/v1/facts/services/readers/base.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The one format that every bank message is turned into.
Moved:   from app/facts/adapters/base.py. Only the imports changed.
"""
from dataclasses import dataclass, field
from datetime import datetime

from app.api.v1.facts.services.entry_check import EntryDates


@dataclass(frozen=True)
class NormalEvent:
    source: str
    message_id: str
    type: str  # cash_movement, payment_instruction, expected_flow, bank_message
    happened_at: datetime | None  # None when the bank gave no time
    payload: dict = field(default_factory=dict)
    raw: str | None = None
    dates: EntryDates | None = None  # for cash movements. The shared date check reads them


class BadMessage(ValueError):
    """The message is missing something important, or cannot be read."""
