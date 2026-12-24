"""Saved stress tests. They are kept when the demo is reset, and they never touch a case."""
from datetime import date, datetime

from sqlalchemy import Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Moment


class StressScenario(Base):
    """One version of a saved scenario. A change adds a new version, and the old one stays."""

    __tablename__ = "stress_scenario"
    __table_args__ = (UniqueConstraint("number", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int]  # the same for every version of one scenario
    version: Mapped[int]
    name: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(400))
    review_on: Mapped[date] = mapped_column(Date)
    problems: Mapped[dict] = mapped_column(JSONB)
    saved_by: Mapped[str] = mapped_column(String(80))
    saved_at: Mapped[datetime] = mapped_column(Moment)


class StressRun(Base):
    """One run of a saved scenario, with the data it used. So the result can be checked later."""

    __tablename__ = "stress_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey(StressScenario.id), index=True)
    run_by: Mapped[str] = mapped_column(String(80))
    run_at: Mapped[datetime] = mapped_column(Moment)
    problems: Mapped[dict] = mapped_column(JSONB)
    picture: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
