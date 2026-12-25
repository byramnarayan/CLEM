"""Moves business time forward, one interesting moment at a time, in one safe transaction."""
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.deadline_clock import reminder_time
from app.api.v1.simulator.services.fake_bank import SimulatedBank
from app.core.clock import minutes
from app.core.database import read_together, session_scope
from app.core.errors import ClemError
from app.core.live import live
from app.models import AppState, ModelVersion
from app.reference_cache import reference_cache
from app.worker.pipeline import Pipeline

GRID = timedelta(minutes=15)  # look at everything at least this often
MOMENT = timedelta(minutes=1)
# Only one change happens at a time. This keeps approvals and new facts from crossing.
_one_at_a_time = threading.RLock()


@contextmanager
def changing() -> Iterator[Session]:
    """Every write in CLEM goes through here."""
    with _one_at_a_time:
        try:
            with session_scope() as session:
                yield session
        except BaseException:
            reference_cache.clear()
            raise
        live.bump()


def read_clock(session: Session) -> dict:
    state = session.get(AppState, "clock")
    if state is None:
        raise ClemError("The demo day has not started. Run the setup first.", "no_day")
    return {**state.value, "now": datetime.fromisoformat(state.value["now"])}


def save_clock(session: Session, **changes) -> None:
    state = session.get(AppState, "clock")
    if "now" in changes:
        changes["now"] = changes["now"].isoformat()
    state.value = {**state.value, **changes}


def active_model(session: Session) -> dict | None:
    return session.scalar(select(ModelVersion.params).where(ModelVersion.status == "active"))


def _advance(session: Session, until: datetime | None, minutes_more: float) -> None:
    clock, plan, broken, model = read_together(
        read_clock, SimulatedBank.read_plan, SimulatedBank.read_broken, active_model)
    now = clock["now"]
    until = until or now + minutes(minutes_more)
    if until < now:
        raise ClemError("The clock cannot go back. Reset the demo day instead.")
    bank = SimulatedBank(session, plan, broken)
    pipeline = Pipeline(session, now, model)
    while True:
        moment = min((t for t in _moments(bank, pipeline, now) if now < t <= until), default=until)
        _process(bank, pipeline, moment)
        now = moment
        if now >= until:
            break
    save_clock(session, now=until)
    _forget_old_history(pipeline)


def _process(bank: SimulatedBank, pipeline: Pipeline, now: datetime) -> None:
    pipeline.day.now = now
    bank.heartbeats(list(pipeline.day.feeds.values()), now)
    bank.deliver(pipeline.day, now)
    pipeline.step(now)


def _moments(bank: SimulatedBank, pipeline: Pipeline, now: datetime) -> Iterator[datetime]:
    """The times at which something could change."""
    day = pipeline.day
    yield now + GRID - (now - day.start) % GRID
    planned = bank.next_time(now)
    if planned:
        yield planned
    for entry in day.held.values():
        if entry.movement.booked_at:
            yield entry.movement.booked_at
    for flow in day.flows.values():
        if flow.status != "open":
            continue
        if flow.kind == "funding":
            yield flow.due_at + minutes(day.setting("confirm_minutes")) + MOMENT
        elif flow.direction == "in":
            yield flow.due_at + minutes(day.reference.parties[flow.counterparty_id].tolerance_minutes)
    for case in day.open_cases():
        if case.clock_ends_at:
            yield case.clock_ends_at
            yield case.clock_ends_at + MOMENT
            yield case.clock_ends_at - reminder_time(day, case)
        card = day.cards.get(case.id)
        if card and card.decide_by:
            yield card.decide_by
    for feed in day.feeds.values():
        yield feed.last_heartbeat + minutes(feed.limit_minutes) + MOMENT


def _forget_old_history(pipeline: Pipeline) -> None:
    if pipeline.history_changed:
        reference_cache.clear()


def change_now(action: Callable[[Pipeline], object]) -> object:
    """Do what a person asked, then bring cards and clocks up to date at the same moment."""
    with changing() as session:
        clock, model = read_together(read_clock, active_model)
        pipeline = Pipeline(session, clock["now"], model)
        answer = action(pipeline)
        pipeline.step(clock["now"])
        _forget_old_history(pipeline)
        return answer


def move_clock(until: datetime | None = None, minutes_more: float = 0) -> None:
    """Process everything between the clock and `until`, in the order it happens."""
    with changing() as session:
        _advance(session, until, minutes_more)


def change_bank_plan(change: Callable[[Session, datetime], None]) -> None:
    """Change what the simulated bank will do, then let CLEM react at the same moment."""
    with _one_at_a_time:
        with changing() as session:
            change(session, read_clock(session)["now"])
        move_clock()
