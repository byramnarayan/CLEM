"""Things that change rarely: people, accounts, banks, feeds and settings."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

Money = Numeric(20, 2)
Moment = DateTime(timezone=True)
# Where an account, a bank or its history comes from.
MADE_UP, LOADED = "made-up", "loaded"


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(30))
    password_hash: Mapped[str | None] = mapped_column(String(200))  # empty until the person chose one
    email: Mapped[str | None] = mapped_column(String(200), unique=True)  # in small letters. Demo people have none
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    session_number: Mapped[int] = mapped_column(default=0, server_default="0")  # a higher one ends older sign-ins

    @property
    def active(self) -> bool:
        return self.status == "active"


class Feed(Base):
    __tablename__ = "feed"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    limit_minutes: Mapped[int]
    last_heartbeat: Mapped[datetime] = mapped_column(Moment)
    state: Mapped[str] = mapped_column(String(20), default="healthy")  # healthy, silent
    # People load files for these accounts. There is no signal, so CLEM cannot notice that the bank went silent.
    by_file: Mapped[bool] = mapped_column(default=False, server_default="false")


class Calendar(Base):
    """The business day of an account. It is data, so wrong hours can be corrected without new code."""

    __tablename__ = "calendar"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    time_zone: Mapped[str | None] = mapped_column(String(60))  # empty means the time zone of CLEM
    opens: Mapped[str] = mapped_column(String(40))  # in words, for the screen
    closes: Mapped[str | None] = mapped_column(String(5))  # from here on it is the next day. Empty means midnight
    open_days: Mapped[list] = mapped_column(JSONB)  # 0 is Monday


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
    source: Mapped[str] = mapped_column(String(20), default=MADE_UP, server_default=MADE_UP)
    minimum_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal(0), server_default="0")  # never moved away
    file_due_by: Mapped[str | None] = mapped_column(String(5))  # when its file must be here. Empty means no fixed time
    calendar_id: Mapped[int | None] = mapped_column(ForeignKey(Calendar.id))  # empty means CLEM's own day
    calendar: Mapped[Calendar | None] = relationship(lazy="joined")


class Counterparty(Base):
    __tablename__ = "counterparty"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    group_name: Mapped[str] = mapped_column(String(40))
    clearing_agent: Mapped[str] = mapped_column(String(80))
    tolerance_minutes: Mapped[int]
    source: Mapped[str] = mapped_column(String(20), default=MADE_UP, server_default=MADE_UP)
    bic: Mapped[str | None] = mapped_column(String(11))
    lei: Mapped[str | None] = mapped_column(String(20))


class CounterpartyAlias(Base):
    """Another way to write the name of one bank. Two people agreed on it."""

    __tablename__ = "counterparty_alias"
    id: Mapped[int] = mapped_column(primary_key=True)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey(Counterparty.id))
    alias: Mapped[str] = mapped_column(String(80))
    clean: Mapped[str] = mapped_column(String(80), unique=True)  # see core/names.py


class ReferenceChange(Base):
    """A new or changed account, bank or alias. Nothing uses it before a second person agrees. An answered row stays."""

    __tablename__ = "reference_change"
    __table_args__ = (
        UniqueConstraint("kind", "key", "version"),
        CheckConstraint("status <> 'approved' OR (decided_by_id IS NOT NULL AND decided_by_id <> proposed_by_id)",
                        name="reference_two_people"),
        Index("uq_reference_waiting", "kind", "key", unique=True, postgresql_where=text("status = 'pending'")))
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # accounts, banks, aliases
    key: Mapped[str] = mapped_column(String(80))  # the account code, or the clean name
    version: Mapped[int]
    old: Mapped[dict | None] = mapped_column(JSONB)  # empty for something new
    new: Mapped[dict] = mapped_column(JSONB)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("clem.source_file.id"))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, approved, rejected
    proposed_by_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    proposed_at: Mapped[datetime] = mapped_column(Moment)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
    reason: Mapped[str | None] = mapped_column(Text)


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
