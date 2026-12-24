"""Lets Ctrl+C stop the backend at once, also while a browser page is open.

Every open page keeps one connection for live updates. Uvicorn waits for open connections before it stops,
so that connection must end when Ctrl+C arrives.
"""
import signal
import threading

stopping = threading.Event()


def listen_for_stop() -> None:
    """Call this after uvicorn has set its own handlers. They still run after ours."""
    stopping.clear()
    if threading.current_thread() is not threading.main_thread():  # for example, in the tests
        return
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):  # SIGBREAK exists only on Windows
        number = getattr(signal, name, None)
        before = signal.getsignal(number) if number else None
        if callable(before):
            signal.signal(number, _stop_then(before))


def _stop_then(before):
    def handler(number, frame):
        stopping.set()
        before(number, frame)
    return handler
