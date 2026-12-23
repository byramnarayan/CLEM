"""The demo clock and the simulated bank's plan for the day."""
from datetime import datetime

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.reference import Moment


class AppState(Base):
    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)


class SimEvent(Base):
    __tablename__ = "sim_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    due_at: Mapped[datetime] = mapped_column(Moment)
    kind: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(60), default="")
    payload: Mapped[dict] = mapped_column(JSONB)
    done: Mapped[bool] = mapped_column(default=False)
