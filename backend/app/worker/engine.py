"""Moves business time forward, one interesting moment at a time, in one safe transaction."""
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.deadline_clock import reminder_time
from app.api.v1.simulator.services.fake_bank import SimulatedBank
from app.core.clock import minutes, real_now, zone
from app.core.database import read_together, reading_own_steps, session_scope, take_change_lock
from app.core.errors import ClemError
from app.core.kind import is_live
from app.core.live import live
from app.models import AppState, ModelVersion
from app.reference_cache import reference_cache
from app.worker.new_day import changes, turn
from app.worker.pipeline import Pipeline

GRID = timedelta(minutes=15)  # look at everything at least this often
MOMENT = timedelta(minutes=1)
WAS_OFF = timedelta(minutes=5)  # a live system looks every minute, so a longer gap means that it did not run
TAKES_OVER = timedelta(minutes=3)
# Only one change happens at a time. This keeps approvals and new facts from crossing. The database lock does
# this for all backends. The lock here keeps the waiting threads of this backend from using up its connections.
_one_at_a_time = threading.RLock()
_inside = threading.local()


@contextmanager
def changing() -> Iterator[Session]:
    """Every write in CLEM goes through here: one transaction, and the lock before its first read.

    Never call the AI provider or another outside service in here. Everybody else would have to wait for it.
    """
    with _one_at_a_time:
        if getattr(_inside, "busy", False):
            raise RuntimeError("A change was started inside another change. It would wait for itself.")
        _inside.busy = True
        try:
            with session_scope() as session:
                take_change_lock(session)
                yield session
        except BaseException:
            reference_cache.clear()
            raise
        finally:
            _inside.busy = False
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


def _ready(session: Session) -> Pipeline:
    """The day as it is now. In a live system the time goes on by itself, so first everything until now is done."""
    if is_live():
        return _until_now(session)
    clock, model = read_together(read_clock, active_model)
    return Pipeline(session, clock["now"], model)


def _until_now(session: Session) -> Pipeline:
    """From the last saved moment to the real time, step by step, also when CLEM was off for some days."""
    clock, model = read_together(read_clock, active_model)
    now = clock["now"]
    until = max(real_now(), now)  # when the clock of the computer was set back, CLEM waits
    if until - now > WAS_OFF:
        session.merge(AppState(key="off", value={"from": now.isoformat(), "to": until.isoformat()}))
    pipeline = Pipeline(session, now, model)
    while now < until:
        now = min((t for t in _moments(None, pipeline, now) if now < t <= until), default=until)
        if changes(pipeline.day, now):
            turn(pipeline.day, now)
            _forget_old_history(pipeline)
            with reading_own_steps(session):
                pipeline = Pipeline(session, now, model)
        pipeline.day.was_off = until - now > WAS_OFF
        pipeline.step(now)
    pipeline.day.was_off = False
    save_clock(session, now=until)
    return pipeline


def look_now(name: str) -> bool:
    """One look of a live system at everything. Only one CLEM does this. Another one waits, and takes over when the
    first one stops."""
    with changing() as session:
        saved = session.get(AppState, "looks")
        if saved and saved.value["name"] != name and datetime.fromisoformat(saved.value["until"]) > real_now():
            return False
        session.merge(AppState(key="looks", value={"name": name, "until": (real_now() + TAKES_OVER).isoformat()}))
        _forget_old_history(_until_now(session))
        return True


def _advance(session: Session, until: datetime | None, minutes_more: float) -> None:
    clock, plan, broken, model = read_together(
        read_clock, SimulatedBank.read_plan, SimulatedBank.read_broken, active_model)
    now = clock["now"]
    until = until or now + minutes(minutes_more)
    if is_live():
        raise ClemError("Nobody can move the clock of a live system.", "live")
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


def _moments(bank: SimulatedBank | None, pipeline: Pipeline, now: datetime) -> Iterator[datetime]:
    """The times at which something could change."""
    day = pipeline.day
    yield now + GRID - (now - day.start) % GRID
    planned = bank and bank.next_time(now)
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
        if feed.by_file:
            continue
        yield feed.last_heartbeat + minutes(feed.limit_minutes) + MOMENT


def _forget_old_history(pipeline: Pipeline) -> None:
    if pipeline.history_changed:
        reference_cache.changed(pipeline.session)


def change_now(action: Callable[[Pipeline], object]) -> object:
    """Do what a person asked, then bring cards and clocks up to date at the same moment."""
    with changing() as session:
        pipeline = _ready(session)
        answer = action(pipeline)
        pipeline.step(pipeline.day.now)
        _forget_old_history(pipeline)
        return answer


def change_if_current(refusal: Callable[[Pipeline], ClemError | None], action: Callable[[Pipeline], object]) -> None:
    """
    For decisions. First everything is worked out again under the lock. If people looked at something older, their
    decision is refused and only the new card is saved. When nothing changed, there is no new card to save.
    """
    with changing() as session:
        pipeline = _ready(session)
        pipeline.step(pipeline.day.now)
        refused = refusal(pipeline)
        if refused is None:
            action(pipeline)
            pipeline.step(pipeline.day.now)
        _forget_old_history(pipeline)
    if refused is not None:
        raise refused


def move_clock(until: datetime | None = None, minutes_more: float = 0) -> None:
    """Process everything between the clock and `until`, in the order it happens."""
    with changing() as session:
        _advance(session, until, minutes_more)


def change_and_update(change: Callable[[Session], object],
                      until: Callable[[Session], datetime] | None = None) -> object:
    """A change in two steps: change something, then bring cards and cases up to date. Both are saved, or neither."""
    with changing() as session, reading_own_steps(session):
        answer = change(session)
        session.flush()
        _advance(session, until(session) if until else None, 0)
        return answer


def change_bank_plan(change: Callable[[Session, datetime], None]) -> None:
    """Change what the simulated bank will do, then let CLEM react at the same moment."""
    change_and_update(lambda session: change(session, read_clock(session)["now"]))


def run_clock(minutes_more: float, stop_at_hour: int) -> bool:
    """One step of the running clock. Returns False when the day has ended, and the clock then stops."""
    with changing() as session:
        _advance(session, None, minutes_more)
        if read_clock(session)["now"].astimezone(zone()).hour < stop_at_hour:
            return True
        save_clock(session, running=False)
        return False
