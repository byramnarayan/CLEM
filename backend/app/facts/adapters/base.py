"""The one format that every bank message is turned into."""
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
