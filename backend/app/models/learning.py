"""Human feedback, and the small models that learn from it."""
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Counterparty, Moment, User


class Feedback(Base):
    """A person's correction or confirmation. Never changed. Kept when the demo is reset."""

    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # critical, advice, dismiss, explanation
    case_ref: Mapped[str] = mapped_column(String(200))  # the case title when it was given
    case_key: Mapped[str] = mapped_column(String(80))
    old_value: Mapped[str] = mapped_column(String(80))
    new_value: Mapped[str] = mapped_column(String(80))
    reason_code: Mapped[str] = mapped_column(String(40))
    reason_text: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    user_name: Mapped[str] = mapped_column(String(80))
    at: Mapped[datetime] = mapped_column(Moment)
    features: Mapped[dict] = mapped_column(JSONB, default=dict)
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    source: Mapped[str] = mapped_column(String(20), default="person")  # person, synthetic


class FeedbackResult(Base):
    """What really happened later, saved beside the feedback."""

    __tablename__ = "feedback_result"
    id: Mapped[int] = mapped_column(primary_key=True)
    feedback_id: Mapped[int] = mapped_column(ForeignKey(Feedback.id), unique=True)
    supported: Mapped[bool]
    note: Mapped[str] = mapped_column(Text)


class ModelVersion(Base):
    __tablename__ = "model_version"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(unique=True)
    params: Mapped[dict] = mapped_column(JSONB)  # plain numbers, so anyone can read the model
    metrics: Mapped[dict] = mapped_column(JSONB)
    # candidate, rejected, active, retired, rolled_back
    status: Mapped[str] = mapped_column(String(20))
    trained_at: Mapped[datetime] = mapped_column(Moment)
    trained_by: Mapped[str] = mapped_column(String(80))
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
    note: Mapped[str] = mapped_column(Text, default="")


class LimitSuggestion(Base):
    """A proposed change to how long CLEM waits before it calls a receipt late."""

    __tablename__ = "limit_suggestion"
    __table_args__ = (CheckConstraint("new_minutes BETWEEN 5 AND 60", name="limit_range"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey(Counterparty.id))
    old_minutes: Mapped[int]
    new_minutes: Mapped[int]
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    made_at: Mapped[datetime] = mapped_column(Moment)
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
