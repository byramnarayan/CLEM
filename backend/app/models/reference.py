"""Things that change rarely: people, accounts, banks, feeds and settings."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

Money = Numeric(20, 2)
Moment = DateTime(timezone=True)


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(200))


class Feed(Base):
    __tablename__ = "feed"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    limit_minutes: Mapped[int]
    last_heartbeat: Mapped[datetime] = mapped_column(Moment)
    state: Mapped[str] = mapped_column(String(20), default="healthy")  # healthy, silent


class Account(Base):
    __tablename__ = "account"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    correspondent: Mapped[str] = mapped_column(String(80))
    currency: Mapped[str] = mapped_column(String(3))
    opening_balance: Mapped[Decimal] = mapped_column(Money)
    opening_balance_date: Mapped[date | None]  # the day this balance belongs to. Empty means the CLEM day
    has_unscheduled: Mapped[bool] = mapped_column(default=False)
    may_move: Mapped[bool] = mapped_column(default=True, server_default="true")  # our own cash, and we may use it
    feed_id: Mapped[int] = mapped_column(ForeignKey(Feed.id))


class Counterparty(Base):
    __tablename__ = "counterparty"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    group_name: Mapped[str] = mapped_column(String(40))
    clearing_agent: Mapped[str] = mapped_column(String(80))
    tolerance_minutes: Mapped[int]


class Setting(Base):
    """A cost, limit or time. A change adds a new version; the old one stays."""

    __tablename__ = "setting"
    __table_args__ = (UniqueConstraint("key", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60))
    version: Mapped[int]
    value: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    set_by: Mapped[str] = mapped_column(String(80))
    approved_by: Mapped[str] = mapped_column(String(80))
    valid_from: Mapped[datetime] = mapped_column(Moment)


class SettingChange(Base):
    __tablename__ = "setting_change"
    __table_args__ = (CheckConstraint("decided_by_id <> proposed_by_id", name="setting_two_people"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60))
    old_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    new_value: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    reason: Mapped[str] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    proposed_by_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    proposed_at: Mapped[datetime] = mapped_column(Moment)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
