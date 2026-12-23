"""Tells open screens that something changed, without asking the database."""
import threading


class LiveVersion:
    def __init__(self) -> None:
        self._value = 0
        self._changed = threading.Condition()

    @property
    def value(self) -> int:
        return self._value

    def bump(self) -> None:
        with self._changed:
            self._value += 1
            self._changed.notify_all()


live = LiveVersion()
