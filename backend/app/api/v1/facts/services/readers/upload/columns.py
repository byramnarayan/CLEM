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
DATE = Column("date", "The day, written as 2026-12-31")
TIME = Column("time", "The local time, written as 14:30")

# Accounts, banks and other names. One mistake stops the whole file, and a second person must agree.
REFERENCE_KINDS = ("banks", "aliases", "accounts", "holidays", "payouts", "payments")  # in the order in which they
# need each other
HISTORY_KINDS = ("past_delays", "past_unplanned")
GROUPS = ("large banks", "regional banks", "clearing houses", "agents", "own accounts")
USES = ("any use", "payments only")

# One change to one payment of the plan. It comes from the screen only, so it has no file.
PAYMENT_CHANGE = (
    Column("reference", "The payment in the plan"), Column("action", "change or cancel"),
    Column("amount", "The new amount", required=False), Column("why", "The reason"))

KINDS: dict[str, tuple[Column, ...]] = {
    "expected_flows": (
        REFERENCE, ACCOUNT, Column("counterparty", "The other bank, by a name or alias that CLEM knows"), DIRECTION,
        Column("kind", "What the payment is for, for example FX settlement"), AMOUNT, CURRENCY, DATE, TIME,
        Column("fixed_deadline", "yes when the payment cannot be made later. Empty means no", required=False),
        Column("late_charge", "What the other bank charges when we pay late", required=False),
        Column("uetr", "The unique number of the payment, if the other bank gave it", required=False)),
    "bank_movements": (
        Column("bank_reference", "The bank's own number for this movement. It must be different on every row"),
        REFERENCE, ACCOUNT, Column("counterparty", "The other bank, if it is known", required=False), DIRECTION,
        AMOUNT, CURRENCY, DATE, TIME),
    "banks": (
        Column("name", "The name of the bank"),
        Column("group", f"Banks that behave alike. One of: {', '.join(GROUPS)}"),
        Column("bic", "The BIC of the bank, 8 or 11 characters", required=False),
        Column("lei", "The LEI of the bank, 20 characters", required=False),
        Column("agent", "The bank that clears for it. Empty means the bank itself", required=False),
        Column("tolerance_minutes", "How late its money may be before CLEM opens a case. Empty means 15",
               required=False)),
    "aliases": (
        Column("alias", "Another way to write the name, for example KESTREL BK"),
        Column("bank", "The name of the bank. An alias belongs to one bank")),
    "accounts": (
        Column("code", "Your code for the account. It never changes"),
        Column("name", "The name that people see"),
        Column("bank", "The bank that holds the account"),
        Column("currency", "USD. CLEM works with one currency"),
        Column("opening_balance", "The bank's balance at the start of the business day. It can be below zero"),
        Column("opening_balance_date", "The business day of that balance, written as 2026-12-31"),
        Column("minimum_balance", "Cash that must stay when CLEM looks for money to move. Empty means 0",
               required=False),
        Column("permitted_use", f"{USES[0]}, or {USES[1]} when its cash may not move to another account. "
                                f"Empty means {USES[1]}", required=False),
        Column("calendar", "The code of its business day, for example IN or US. Empty means CLEM's own day",
               required=False),
        Column("file_due_by", "When the bank's file of the day must be here, for example 09:00. Empty means no fixed "
                              "time", required=False)),
    "holidays": (
        Column("calendar", "The code of the calendar, for example US or IN"),
        Column("date", "The closed day, written as 2027-01-26. Load all days of the year together"),
        Column("name", "The name of the holiday"),
        Column("closes_early", "Only when the day is open and ends early, for example 13:00. Empty means closed",
               required=False)),
    "payouts": (
        Column("name", "What it is, for example Salaries. It never changes"),
        ACCOUNT, Column("bank", "The other bank, by a name or alias that CLEM knows"), DIRECTION, AMOUNT, TIME,
        Column("repeats", "weekly, monthly or last business day"),
        Column("on", "A weekday such as friday for weekly, or a day from 1 to 31 for monthly", required=False),
        Column("if_closed", "day before, day after or skip, when that day is closed"),
        Column("fixed_deadline", "yes when the payment cannot be made later. Empty means no", required=False),
        Column("late_charge", "What the other bank charges when we pay late", required=False),
        Column("starts", "The first possible day, written as 2027-01-01"),
        Column("ends", "The last possible day. Empty means no end", required=False)),
    "past_delays": (
        Column("bank", "The bank that paid: its name, or another name that CLEM knows"),
        Column("expected_time", "When the money was due, in local time, written as 2026-12-01 13:00"),
        Column("actual_time", "When the bank booked it. A date without a time proves no delay"),
        Column("amount", "More than zero, in the number format you chose")),
    "past_unplanned": (
        ACCOUNT, Column("date", "The past day, written as 2026-12-01"),
        Column("half_hour", "When the half hour starts, from 08:00 to 17:30. Leave out one with no unplanned cash"),
        Column("net_amount", "Money in minus money out. It can be below zero")),
}
