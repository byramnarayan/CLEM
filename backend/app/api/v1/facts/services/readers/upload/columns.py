"""
File:    app/api/v1/facts/services/readers/upload/columns.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The columns of each kind of file. The sample files and the checks both use this list.
Moved:   from app/facts/upload/columns.py. Only the imports changed.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    name: str
    help: str
    required: bool = True


REFERENCE = Column("reference", "The payment reference that both banks use")
ACCOUNT = Column("account", "The account code, for example NOSTRO-USD-1")
DIRECTION = Column("direction", "in for money we receive, out for money we pay")
AMOUNT = Column("amount", "More than zero, in the number format you chose")
CURRENCY = Column("currency", "The currency of the account, for example USD")
DATE = Column("date", "The demo day, written as 2026-12-31")
TIME = Column("time", "The local time, written as 14:30")

KINDS: dict[str, tuple[Column, ...]] = {
    "expected_flows": (
        REFERENCE, ACCOUNT, Column("counterparty", "The other bank, with the same name as in CLEM"), DIRECTION,
        Column("kind", "What the payment is for, for example FX settlement"), AMOUNT, CURRENCY, DATE, TIME,
        Column("fixed_deadline", "yes when the payment cannot be made later. Empty means no", required=False),
        Column("late_charge", "What the other bank charges when we pay late", required=False),
        Column("uetr", "The unique number of the payment, if the other bank gave it", required=False)),
    "bank_movements": (
        Column("bank_reference", "The bank's own number for this movement. It must be different on every row"),
        REFERENCE, ACCOUNT, Column("counterparty", "The other bank, if it is known", required=False), DIRECTION,
        AMOUNT, CURRENCY, DATE, TIME),
}
