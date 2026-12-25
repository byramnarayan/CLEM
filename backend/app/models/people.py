"""Who may use CLEM, who agreed to it, and when they signed in."""
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Moment, User


class UserChange(Base):
    """A new person, another role, an end of a block or a new link needs two people. Blocking works at once."""

    __tablename__ = "user_change"
    __table_args__ = (
        CheckConstraint("status <> 'approved' OR (decided_by_id IS NOT NULL AND proposed_by_id IS NOT NULL AND "
                        "decided_by_id <> proposed_by_id AND decided_by_id <> user_id)", name="user_change_two_people"),
        Index("uq_user_change_waiting", "user_id", unique=True, postgresql_where=text("status = 'pending'")))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    kind: Mapped[str] = mapped_column(String(20))  # add, role, unblock, link, block
    old: Mapped[dict | None] = mapped_column(JSONB)
    new: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))  # pending, approved, rejected. A block is "done" at once
    proposed_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))  # empty for the first two people
    proposed_at: Mapped[datetime] = mapped_column(Moment)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
    answer_reason: Mapped[str | None] = mapped_column(Text)


class SignInLink(Base):
    """A link to choose a password. Only fingerprints are saved, and the link alone is not enough."""

    __tablename__ = "sign_in_link"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    link_fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    code_hash: Mapped[str] = mapped_column(String(200))
    valid_until: Mapped[datetime] = mapped_column(Moment)
    wrong_tries: Mapped[int] = mapped_column(default=0, server_default="0")
    used_at: Mapped[datetime | None] = mapped_column(Moment)


class SignInEvent(Base):
    """Add-only. It never holds a password, a link or a code."""

    __tablename__ = "sign_in_event"
    __table_args__ = (Index("ix_sign_in_event", "user_id", "kind", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    kind: Mapped[str] = mapped_column(String(20))  # signed_in, refused, password_set, mail
    at: Mapped[datetime] = mapped_column(Moment)
