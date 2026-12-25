"""First-time setup. A demo gets the made-up bank and today's demo day. A live system starts empty.

Run it with:  python -m app.setup
It is safe to run again. Add --reset to start a new demo day.
In a live system, add the first Admin and the first senior once:
    python -m app.setup --first-people "Ada Nord" ada@bank.example "Sam West" sam@bank.example
"""
import argparse
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth.services.links import address
from app.api.v1.auth.services.people import first_people
from app.api.v1.simulator.services.day_plan import START_CLOCK
from app.api.v1.simulator.services.seed import (
    add_new_people,
    add_new_settings,
    seed_live,
    seed_reference,
    start_day,
)
from app.core.clock import at_local, zone
from app.core.config import get_settings
from app.core.errors import NotAllowed
from app.core.kind import LIVE, is_live
from app.core.logging import setup_logging
from app.models import AppState, SystemKind
from app.reference_cache import reference_cache
from app.worker.engine import change_and_update, changing, read_clock

log = logging.getLogger("clem.setup")
SHORTEST_SECRET = 32


def upgrade_tables() -> None:
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")


def new_demo_day(name: str = "usual") -> None:
    """Clears the day and plans a new one. If anything fails, the old day stays."""
    need_demo_kind()
    change_and_update(lambda session: start_day(session, name), until=lambda session: at_local(
        read_clock(session)["now"].astimezone(zone()).date(), START_CLOCK))


def need_demo_kind() -> None:
    if is_live():
        raise NotAllowed("This is a live system. It has no demo day, and nobody can move its clock.")


def need_demo_mode() -> None:
    need_demo_kind()
    if not get_settings().demo_mode:
        raise NotAllowed("This works only in demo mode. Set DEMO_MODE=true in .env, then start CLEM again.")


def check_live_settings() -> None:
    """A live system does not start with settings that are only safe for a demo."""
    chosen = get_settings()
    if not is_live():
        return
    wrong = []
    if chosen.demo_mode:
        wrong.append("DEMO_MODE must be false")
    if not chosen.cookie_secure:
        wrong.append("COOKIE_SECURE must be true, so the sign-in goes only over https")
    if len(chosen.session_secret) < SHORTEST_SECRET:
        wrong.append(f"SESSION_SECRET needs at least {SHORTEST_SECRET} characters")
    if wrong:
        raise SystemExit(f"CLEM_KIND is live, so {'; '.join(wrong)}. Change this in the .env file.")


def fix_kind(session: Session) -> None:
    """The first start decides. After that the setting must say the same as the database."""
    wanted, saved = get_settings().clem_kind, session.get(SystemKind, 1)
    if saved is None:
        session.add(SystemKind(id=1, kind=wanted))
        session.flush()
    elif saved.kind != wanted:
        raise SystemExit(f"This database belongs to a {saved.kind} system, but CLEM_KIND is {wanted}. A database never "
                         "changes its kind. Use another DATABASE_URL, or correct CLEM_KIND.")


def prepare(reset: bool = False) -> None:
    if reset:
        need_demo_mode()
    check_live_settings()
    upgrade_tables()
    with changing() as session:
        fix_kind(session)
        if is_live():
            if seed_live(session):
                log.info("The live system is ready. It is empty. Add the first people now, see app/setup.py")
        else:
            if seed_reference(session):
                log.info("The made-up bank was created")
            add_new_people(session)
        add_new_settings(session)
        started = session.scalar(select(AppState.key).where(AppState.key == "clock"))
    if reset or not started:
        new_demo_day()
        log.info("The demo day is ready")


def add_first_people(values: list[str]) -> None:
    """Prints the link and the code of both people. Give each of them only their own."""
    if get_settings().clem_kind != LIVE:
        raise NotAllowed("Only a live system needs this. The demo has its own people.")
    names = [(values[0], values[1], "admin"), (values[2], values[3], "senior")]
    with changing() as session:
        made = first_people(session, names)
        lines = [f"{user.name} ({user.role}): {address(link)}\n    code: {code}" for user, link, code in made]
        reference_cache.changed(session)
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Set up the CLEM database")
    parser.add_argument("--reset", action="store_true", help="start a new demo day")
    parser.add_argument("--first-people", nargs=4, metavar=("ADMIN", "ADMIN_EMAIL", "SENIOR", "SENIOR_EMAIL"),
                        help="the first Admin and the first senior of a live system")
    setup_logging()
    given = parser.parse_args()
    prepare(given.reset)
    if given.first_people:
        add_first_people(given.first_people)
