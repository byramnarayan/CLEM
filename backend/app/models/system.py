"""The clock, the kind of this system, the days of every account, and the simulated bank's plan for the day."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Account, Moment, Money


class AppState(Base):
    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)


class SystemKind(Base):
    """Demo or live. It is written once, and the database refuses every change."""

    __tablename__ = "system_kind"
    __table_args__ = (CheckConstraint("id = 1 AND kind IN ('demo', 'live')", name="system_kind_one"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))


class AccountDay(Base):
    """One business day of one account in a live system. Balances here are the ones of the bank's book: they also hold
    money that is still under review. After the close, the figures never change."""

    __tablename__ = "account_day"
    __table_args__ = (UniqueConstraint("account_id", "day"),
                      Index("uq_account_day_open", "account_id", unique=True, postgresql_where=text("closing IS NULL")))
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    day: Mapped[date]
    opening: Mapped[Decimal] = mapped_column(Money)
    closing: Mapped[Decimal | None] = mapped_column(Money)  # empty while the day is open
    # About the opening: given (the first one), worked_out, confirmed, differs, corrected, kept
    state: Mapped[str] = mapped_column(String(20))
    bank_figure: Mapped[Decimal | None] = mapped_column(Money)  # what the bank says the opening is
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("clem.statement.id"))
    correction: Mapped[Decimal] = mapped_column(Money, default=Decimal(0), server_default="0")  # already in the opening
    closed_at: Mapped[datetime | None] = mapped_column(Moment)
    answered_by: Mapped[str | None] = mapped_column(String(80))
    answered_at: Mapped[datetime | None] = mapped_column(Moment)
    answer_reason: Mapped[str | None] = mapped_column(Text)


class SimEvent(Base):
    __tablename__ = "sim_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    due_at: Mapped[datetime] = mapped_column(Moment)
    kind: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(60), default="")
    payload: Mapped[dict] = mapped_column(JSONB)
    done: Mapped[bool] = mapped_column(default=False)
