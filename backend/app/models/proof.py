"""Saved results of the model tests."""
from datetime import datetime

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Moment


class ModelTest(Base):
    """One run of a model test. Kept when the demo is reset."""

    __tablename__ = "model_test"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # forecast, agent
    status: Mapped[str] = mapped_column(String(20))  # running, finished, stopped, failed
    started_at: Mapped[datetime] = mapped_column(Moment)
    updated_at: Mapped[datetime] = mapped_column(Moment)
    run_by: Mapped[str] = mapped_column(String(80))
    note: Mapped[str] = mapped_column(String(300), default="")
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
