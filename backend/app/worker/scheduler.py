"""Moves the demo clock while it is running. It does nothing, and uses no database, when paused."""
import logging
import threading

from app.api.v1.agent.services.agent_jobs import agent_jobs
from app.core.clock import zone
from app.core.database import session_scope
from app.core.errors import ClemError
from app.worker.engine import changing, move_clock, read_clock, save_clock

log = logging.getLogger(__name__)

SECONDS_BETWEEN_STEPS = 5
DAY_ENDS_AFTER_HOURS = 19


class Scheduler:
    """The part that would listen to real bank systems in production."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._running = threading.Event()
        self._speed = 1
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with session_scope() as session:
            clock = read_clock(session)
        self.set_running(clock["running"], clock["speed"])
        self._thread = threading.Thread(target=self._loop, name="clock", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._running.set()

    def set_running(self, running: bool, speed: int = 1) -> None:
        self._speed = speed
        if running:
            self._running.set()
        else:
            self._running.clear()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._running.wait()
            if self._stop.wait(SECONDS_BETWEEN_STEPS) or not self._running.is_set():
                continue
            try:
                self._tick()
            except ClemError as error:
                log.warning("The clock stopped: %s", error.message)
                self._running.clear()
            except Exception:  # for example, the database was away for a moment
                log.exception("One clock step failed. It will be tried again.")

    def _tick(self) -> None:
        """`speed` is business minutes for each real minute."""
        move_clock(minutes_more=SECONDS_BETWEEN_STEPS / 60 * self._speed)
        agent_jobs.look_for_work()
        with session_scope() as session:
            clock = read_clock(session)
        if clock["now"].astimezone(zone()).hour >= DAY_ENDS_AFTER_HOURS:
            with changing() as session:
                save_clock(session, running=False)
            self._running.clear()


scheduler = Scheduler()
