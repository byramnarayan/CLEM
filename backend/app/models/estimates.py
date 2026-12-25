"""History and forecasts."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import MADE_UP, Account, Counterparty, Moment, Money


class ReceiptHistory(Base):
    """How late each past receipt was. New results are added as they happen."""

    __tablename__ = "receipt_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey(Counterparty.id), index=True)
    due_at: Mapped[datetime] = mapped_column(Moment)
    delay_minutes: Mapped[int]
    amount: Mapped[Decimal] = mapped_column(Money)
    source: Mapped[str] = mapped_column(String(20), default="synthetic")  # synthetic, observed, loaded


class UnscheduledDay(Base):
    """Net unscheduled cash per 30-minute slot on one past day."""

    __tablename__ = "unscheduled_day"
    __table_args__ = (UniqueConstraint("account_id", "day", "source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    day: Mapped[date]
    slots: Mapped[list] = mapped_column(JSONB)  # 20 half hours from 08:00. Empty when a file had no row for it
    source: Mapped[str] = mapped_column(String(20), default=MADE_UP, server_default=MADE_UP)


class Forecast(Base):
    __tablename__ = "forecast"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    made_at: Mapped[datetime] = mapped_column(Moment)
    model: Mapped[str] = mapped_column(String(60))
    slots: Mapped[list] = mapped_column(JSONB)  # [{start, low, middle, high}]
    covariates: Mapped[list | None] = mapped_column(JSONB)  # what it knew besides past cash. Usually empty
