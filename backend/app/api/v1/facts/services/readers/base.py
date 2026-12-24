"""
File:    app/api/v1/facts/services/readers/base.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The one format that every bank message is turned into.
Moved:   from app/facts/adapters/base.py. Only the imports changed.
"""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class NormalEvent:
    source: str
    message_id: str
    type: str  # cash_movement, payment_instruction, expected_flow, bank_message
    happened_at: datetime
    payload: dict = field(default_factory=dict)
    raw: str | None = None


class BadMessage(ValueError):
    """The message is missing something important, or cannot be read."""
