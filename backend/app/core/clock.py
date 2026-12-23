"""Business time. The demo day runs on its own clock, so 13:00 can be shown at any hour."""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def zone() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


def real_now() -> datetime:
    return datetime.now(UTC)


def local_today() -> date:
    return real_now().astimezone(zone()).date()


def at_local(day: date, clock: str) -> datetime:
    """at_local(day, "13:00") gives that local time, stored as UTC."""
    hour, minute = map(int, clock.split(":"))
    return datetime.combine(day, time(hour, minute), zone()).astimezone(UTC)


def show_time(moment: datetime) -> str:
    return moment.astimezone(zone()).strftime("%H:%M")


def minutes(value: float) -> timedelta:
    return timedelta(minutes=float(value))
