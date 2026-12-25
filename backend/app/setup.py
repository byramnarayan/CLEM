"""First-time setup: tables, the made-up bank and today's demo day.

Run it with:  python -m app.setup
It is safe to run again. Add --reset to start a new demo day.
"""
import argparse
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.api.v1.simulator.services.day_plan import START_CLOCK
from app.api.v1.simulator.services.seed import add_new_settings, seed_reference, start_day
from app.core.clock import at_local, zone
from app.core.config import get_settings
from app.core.errors import NotAllowed
from app.core.logging import setup_logging
from app.models import AppState
from app.worker.engine import change_and_update, changing, read_clock

log = logging.getLogger("clem.setup")


def upgrade_tables() -> None:
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")


def new_demo_day(name: str = "usual") -> None:
    """Clears the day and plans a new one. If anything fails, the old day stays."""
    change_and_update(lambda session: start_day(session, name), until=lambda session: at_local(
        read_clock(session)["now"].astimezone(zone()).date(), START_CLOCK))


def need_demo_mode() -> None:
    if not get_settings().demo_mode:
        raise NotAllowed("This works only in demo mode. Set DEMO_MODE=true in .env, then start CLEM again.")


def prepare(reset: bool = False) -> None:
    if reset:
        need_demo_mode()
    upgrade_tables()
    with changing() as session:
        if seed_reference(session):
            log.info("The made-up bank was created")
        add_new_settings(session)
        started = session.scalar(select(AppState.key).where(AppState.key == "clock"))
    if reset or not started:
        new_demo_day()
        log.info("The demo day is ready")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Set up the CLEM database")
    parser.add_argument("--reset", action="store_true", help="start a new demo day")
    setup_logging()
    prepare(parser.parse_args().reset)
