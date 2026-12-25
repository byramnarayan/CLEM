"""What the bank told us, and what we expected."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Account, Counterparty, Moment, Money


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
    # open, settled, held, failed, cancelled
    status: Mapped[str] = mapped_column(String(20), default="open")

    @property
    def remaining(self) -> Decimal:
        return max(self.amount - self.settled_amount, Decimal(0))


class Movement(Base):
    """Cash that actually moved on an account."""

    __tablename__ = "movement"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    event_id: Mapped[int] = mapped_column(ForeignKey(Event.id))
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey(Counterparty.id))
    direction: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Money)
    reference: Mapped[str] = mapped_column(String(80))
    booked_at: Mapped[datetime | None] = mapped_column(Moment)  # empty when the bank gave no time
    booking_date: Mapped[date | None]
    value_date: Mapped[date | None]
    received_at: Mapped[datetime] = mapped_column(Moment)  # when CLEM read it
    date_state: Mapped[str | None] = mapped_column(String(20))  # see facts/services/entry_check.py. None for old rows
    date_notes: Mapped[list] = mapped_column(JSONB, default=list)
    counted_on: Mapped[date | None]  # the CLEM day on which it counts. Empty while it is held
    # new, matched, suggested, duplicate, unexpected, unscheduled, accepted, held, replaced, not_counted
    status: Mapped[str] = mapped_column(String(20), default="new")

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
    __tablename__ = "match"
    id: Mapped[int] = mapped_column(primary_key=True)
    expected_id: Mapped[int] = mapped_column(ForeignKey(ExpectedFlow.id))
    movement_id: Mapped[int] = mapped_column(ForeignKey(Movement.id))
    rule: Mapped[str] = mapped_column(String(120))
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20))  # confirmed, suggested, rejected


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
