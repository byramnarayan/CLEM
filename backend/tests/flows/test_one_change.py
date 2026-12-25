"""One change at a time, in one transaction, also when two backends share the database."""
import threading

import pytest
from sqlalchemy import text

from app.core.database import session_scope
from app.models import AppState
from app.worker import engine
from tests.flows.test_two_backends import _wait_until, _waiting


def test_a_change_in_two_steps_is_saved_together_or_not_at_all(demo, monkeypatch):
    def broken(*_):
        raise RuntimeError("the second step fails")

    monkeypatch.setattr(engine, "_advance", broken)
    with pytest.raises(RuntimeError, match="second step"):
        demo.play("break_feed")
    assert demo.rows(AppState, AppState.key == "broken_feeds", order=AppState.key)[0].value == {"codes": []}


def test_a_failed_reset_keeps_the_day(demo, monkeypatch):
    from app.setup import new_demo_day
    demo.go("14:00")
    cases = [c.id for c in demo.cases("late_receipt")]
    assert cases

    def broken(*_):
        raise RuntimeError("the second step fails")

    monkeypatch.setattr(engine, "_advance", broken)
    with pytest.raises(RuntimeError, match="second step"):
        new_demo_day()
    assert [c.id for c in demo.cases("late_receipt")] == cases


def test_a_change_waits_for_another_backend(demo):
    """The lock is in the database and ends with the transaction that took it."""
    from app.core.database import CHANGE_LOCK
    work = threading.Thread(target=demo.go, args=("13:30",))
    with session_scope() as other:
        other.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": CHANGE_LOCK})
        work.start()
        _wait_until(lambda: _waiting() == 1, 10)
        assert demo.cases("late_receipt") == []
    work.join(30)
    assert demo.cases("late_receipt")


def test_a_change_inside_a_change_is_refused(demo):
    """It would wait for itself for ever."""
    with pytest.raises(RuntimeError, match="inside another change"), engine.changing(), engine.changing():
        pass
