"""What the bank told us, and what we expected."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Account, Counterparty, Moment, Money


class SourceFile(Base):
    """One file that a person loaded. The fingerprint finds it again under any name."""

    __tablename__ = "source_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(20))
    loaded_by: Mapped[str] = mapped_column(String(80))
    loaded_at: Mapped[datetime] = mapped_column(Moment)
    rows_read: Mapped[int | None]  # only for CSV and Excel files
    rows_loaded: Mapped[int | None]
    rows_quarantined: Mapped[int | None]
    kept: Mapped[bool] = mapped_column(default=False, server_default="false")  # not a file of one day. A reset keeps it


class QuarantineRow(Base):
    """A row of a file that CLEM could not read safely. It is only a record: nothing here can ever count as cash."""

    __tablename__ = "quarantine_row"
    __table_args__ = (Index("ix_quarantine_state", "state", "kind"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey(SourceFile.id))
    kind: Mapped[str] = mapped_column(String(20))  # what the file holds, see upload/columns.py
    line: Mapped[int]  # the row number that Excel shows
    key: Mapped[str] = mapped_column(String(200))  # what the row is about. A corrected row has the same one
    values: Mapped[dict] = mapped_column(JSONB)
    number_format: Mapped[str] = mapped_column(String(20))
    problems: Mapped[list] = mapped_column(JSONB)  # [{column, value, fix}]
    accounts: Mapped[list] = mapped_column(JSONB)  # the codes of the accounts that may miss this row
    state: Mapped[str] = mapped_column(String(20), default="waiting")  # waiting, corrected, dismissed
    made_at: Mapped[datetime] = mapped_column(Moment)
    corrected: Mapped[dict | None] = mapped_column(JSONB)
    answered_by: Mapped[str | None] = mapped_column(String(80))
    answered_at: Mapped[datetime | None] = mapped_column(Moment)
    reason: Mapped[str | None] = mapped_column(Text)


class Event(Base):
    """One message from a bank system. Never changed. Corrections are new events."""

    __tablename__ = "event"
    __table_args__ = (UniqueConstraint("source", "message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    source: Mapped[str] = mapped_column(String(40))
    message_id: Mapped[str] = mapped_column(String(80))
    type: Mapped[str] = mapped_column(String(40))
    happened_at: Mapped[datetime] = mapped_column(Moment)
    learned_at: Mapped[datetime] = mapped_column(Moment)
    payload: Mapped[dict] = mapped_column(JSONB)
    raw: Mapped[str | None] = mapped_column(Text)
    corrects_id: Mapped[int | None] = mapped_column(ForeignKey("clem.event.id"))
    file_id: Mapped[int | None] = mapped_column(ForeignKey(SourceFile.id))
    # The entry was already known from this event, so this message has no movement of its own.
    copy_of_id: Mapped[int | None] = mapped_column(ForeignKey("clem.event.id"))


class ExpectedFlow(Base):
    """Money we expect to receive ("in") or must pay ("out")."""

    __tablename__ = "expected_flow"
    __table_args__ = (Index("ix_expected_open", "status", "due_at"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    reference: Mapped[str] = mapped_column(String(60), unique=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    counterparty_id: Mapped[int] = mapped_column(ForeignKey(Counterparty.id))
    direction: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Money)
    due_at: Mapped[datetime] = mapped_column(Moment)
    hard_deadline: Mapped[bool] = mapped_column(default=False)
    late_charge: Mapped[Decimal | None] = mapped_column(Money)
    settled_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    settled_at: Mapped[datetime | None] = mapped_column(Moment)
    uetr: Mapped[str | None] = mapped_column(String(40))  # when the plan has it
    # A small bank fee that was taken off. The receipt is paid, and nobody waits for this amount.
    charge_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0), server_default="0")
    carried_from: Mapped[date | None]  # it was due on this earlier day, and it is still open
    # open, settled, held, failed, cancelled
    status: Mapped[str] = mapped_column(String(20), default="open")

    @property
    def remaining(self) -> Decimal:
        return max(self.amount - self.settled_amount - (self.charge_amount or 0), Decimal(0))


class Statement(Base):
    """One page of a bank statement, and what the check of the whole statement said."""

    __tablename__ = "statement"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id), index=True)
    file_id: Mapped[int | None] = mapped_column(ForeignKey(SourceFile.id))
    number: Mapped[str] = mapped_column(String(80))
    page: Mapped[int]
    last_page: Mapped[bool]
    intraday: Mapped[bool]  # a report during the day may hold only a part of the entries
    opens_day: Mapped[bool]  # its opening balance is the one of the day, not of a page
    opening: Mapped[Decimal | None] = mapped_column(Money)
    closing: Mapped[Decimal | None] = mapped_column(Money)
    entries_total: Mapped[Decimal] = mapped_column(Money)
    business_date: Mapped[date]
    state: Mapped[str] = mapped_column(String(20))  # proven, failed, not_checked
    reason: Mapped[str] = mapped_column(Text)
    answered_by: Mapped[str | None] = mapped_column(String(80))
    answered_at: Mapped[datetime | None] = mapped_column(Moment)
    answer_reason: Mapped[str | None] = mapped_column(Text)


# One live movement for each bank entry. An older version and an entry that waits as a conflict may share its key.
LIVE_ENTRY = text("entry_key IS NOT NULL AND status NOT IN ('replaced', 'not_counted') "
                  "AND date_state IS DISTINCT FROM 'HELD_CONFLICT'")


class Movement(Base):
    """Cash that actually moved on an account."""

    __tablename__ = "movement"
    __table_args__ = (Index("uq_movement_live_entry", "entry_key", unique=True, postgresql_where=LIVE_ENTRY),
                      CheckConstraint("excess_amount BETWEEN 0 AND amount", name="movement_excess"))
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    event_id: Mapped[int] = mapped_column(ForeignKey(Event.id))
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey(Counterparty.id))
    direction: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Money)
    # The part of a counted entry that is more than we expected. It is under review, and never usable.
    # On a reversal: the part that takes back such money.
    excess_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0), server_default="0")
    reference: Mapped[str] = mapped_column(String(80))
    booked_at: Mapped[datetime | None] = mapped_column(Moment)  # empty when the bank gave no time
    booking_date: Mapped[date | None]
    value_date: Mapped[date | None]
    received_at: Mapped[datetime] = mapped_column(Moment)  # when CLEM read it
    date_state: Mapped[str | None] = mapped_column(String(20))  # see facts/services/entry_check.py. None for old rows
    date_notes: Mapped[list] = mapped_column(JSONB, default=list)
    counted_on: Mapped[date | None]  # the CLEM day on which it counts. Empty while it is held
    # new, matched, suggested, duplicate, unexpected, unscheduled, accepted, held, replaced, not_counted, reversed,
    # reversal (it counts when the entry that it cancels counts)
    status: Mapped[str] = mapped_column(String(20), default="new")
    bank_status: Mapped[str | None] = mapped_column(String(10))  # as the bank wrote it. Old rows have none
    servicer_ref: Mapped[str | None] = mapped_column(String(80))  # the bank's own number. The same in every message
    uetr: Mapped[str | None] = mapped_column(String(40))
    end_to_end_id: Mapped[str | None] = mapped_column(String(80))  # empty when the bank wrote "no reference"
    entry_key: Mapped[str | None] = mapped_column(String(200))
    is_reversal: Mapped[bool] = mapped_column(default=False)
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("clem.movement.id"))
    statement_id: Mapped[int | None] = mapped_column(ForeignKey(Statement.id))

    @property
    def seen_at(self) -> datetime:
        """The bank's time, or the time CLEM read it when the bank gave none."""
        return self.booked_at or self.received_at


class MovementChange(Base):
    """One status change of a movement. Never changed."""

    __tablename__ = "movement_change"
    id: Mapped[int] = mapped_column(primary_key=True)
    movement_id: Mapped[int] = mapped_column(ForeignKey(Movement.id), index=True)
    old_status: Mapped[str] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    by: Mapped[str] = mapped_column(String(80))
    at: Mapped[datetime] = mapped_column(Moment)
    reason: Mapped[str] = mapped_column(Text)


class Match(Base):
    """Which expected money an entry pays, and how much of it. A suggestion changes nothing until a person agrees."""

    __tablename__ = "match"
    id: Mapped[int] = mapped_column(primary_key=True)
    expected_id: Mapped[int] = mapped_column(ForeignKey(ExpectedFlow.id))
    movement_id: Mapped[int] = mapped_column(ForeignKey(Movement.id))
    rule: Mapped[str] = mapped_column(String(120))
    rule_code: Mapped[str | None] = mapped_column(String(30))  # see matching/matcher.py. None for old rows
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")  # what agrees and what does not, in words
    amount: Mapped[Decimal] = mapped_column(Money)  # the applied amount
    status: Mapped[str] = mapped_column(String(20))  # confirmed, suggested, rejected, reversed
    answered_by: Mapped[str | None] = mapped_column(String(80))
    answered_at: Mapped[datetime | None] = mapped_column(Moment)
    answer_reason: Mapped[str | None] = mapped_column(Text)


class PaymentInstruction(Base):
    """A payment waiting in the bank's release queue."""

    __tablename__ = "payment_instruction"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    event_id: Mapped[int] = mapped_column(ForeignKey(Event.id))
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey(Counterparty.id))
    expected_id: Mapped[int | None] = mapped_column(ForeignKey(ExpectedFlow.id))
    amount: Mapped[Decimal] = mapped_column(Money)
    reference: Mapped[str] = mapped_column(String(80))
    release_at: Mapped[datetime] = mapped_column(Moment)
    hard_deadline: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new, checked, flagged, held, released


class BankMessage(Base):
    """Free text from another bank. Always treated as data, never as an instruction."""

    __tablename__ = "bank_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey(Event.id))
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey(Counterparty.id))
    text: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(Moment)
    category: Mapped[str | None] = mapped_column(String(40))
    category_by: Mapped[str | None] = mapped_column(String(60))
