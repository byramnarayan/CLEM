"""Does more knowledge about the day make the forecast better? The tests, and what people decided."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Account, Moment, User


class CovariateTest(Base):
    __tablename__ = "covariate_test"
    __table_args__ = (CheckConstraint(
        "decision <> 'on' OR (passed AND answered_by_id IS NOT NULL AND answered_by_id <> asked_by_id)",
        name="covariates_two_people"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    status: Mapped[str] = mapped_column(String(20))  # running, finished, failed
    started_at: Mapped[datetime] = mapped_column(Moment)
    run_by: Mapped[str] = mapped_column(String(80))
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    passed: Mapped[bool] = mapped_column(default=False)
    decision: Mapped[str] = mapped_column(String(20), default="none")  # none, asked, on, rejected, off
    asked_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    answered_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    answered_at: Mapped[datetime | None] = mapped_column(Moment)
    reason: Mapped[str | None] = mapped_column(Text)


class PayDays(Base):
    """The days of the month on which salaries are paid. A new list is a new row, so CLEM knows since when it holds."""

    __tablename__ = "pay_days"
    id: Mapped[int] = mapped_column(primary_key=True)
    days: Mapped[list] = mapped_column(JSONB)
    known_on: Mapped[date]
    set_by_id: Mapped[int] = mapped_column(ForeignKey(User.id))
