"""Looking back at an earlier day of a live system. It can only be read."""
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.clock import at_local, zone
from app.core.errors import ClemError
from app.core.kind import is_live
from app.models import AccountDay, AppState, Case


def limits(day: date) -> tuple[datetime, datetime]:
    start = at_local(day, "00:00")
    return start, at_local(day + timedelta(days=1), "00:00")


def today_of(now: datetime) -> date:
    return now.astimezone(zone()).date()


def check_day(day: date, now: datetime) -> None:
    if not is_live():
        raise ClemError("The demo has only one day.", "one_day")
    if day > today_of(now):
        raise ClemError("This day is in the future.", "bad_day")


def cases_on(day: date) -> list:
    """The conditions for the cases that were open on this day, or were closed on it."""
    start, end = limits(day)
    return [Case.opened_at < end, or_(Case.closed_at.is_(None), Case.closed_at >= start)]


def days_known(session: Session, now: datetime) -> dict:
    """The first day that can be read, and the last time in which CLEM was off."""
    off = session.get(AppState, "off")
    recent = off and datetime.fromisoformat(off.value["to"]) > now - timedelta(days=1)
    return {"live": is_live(), "now": now, "today": today_of(now), "off": off.value if recent else None,
            "first": session.scalar(select(func.min(AccountDay.day))) if is_live() else None}
