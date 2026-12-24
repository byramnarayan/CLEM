"""The backend runs by itself, says where the screens are, writes errors in the terminal and stops on Ctrl+C."""
import logging
import signal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import screens
from app.api.errors import add_error_answers
from app.core import shutdown
from app.core.errors import ClemError


def test_the_backend_says_where_the_screens_are():
    app = FastAPI()
    screens.add_screens(app)
    page = TestClient(app).get("/")
    assert "npm run dev" in page.json()["message"]


def test_docker_can_still_send_the_built_screens(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("the app")
    app = FastAPI()
    add_error_answers(app)
    screens._send_built_screens(app, tmp_path)
    browser = TestClient(app)
    assert browser.get("/value").text == "the app"
    assert browser.get("/api/nothing").status_code == 404


def test_missing_built_screens_are_named(tmp_path):
    with pytest.raises(RuntimeError, match="npm run build"):
        screens._send_built_screens(FastAPI(), tmp_path)


def test_a_refused_request_is_written_in_the_terminal(caplog):
    app = FastAPI()
    add_error_answers(app)

    @app.get("/broken")
    def broken():
        raise ClemError("The amount is wrong.", "bad_amount")

    with caplog.at_level(logging.WARNING, logger="clem.errors"):
        assert TestClient(app).get("/broken").status_code == 400
    assert "GET /broken was refused (400, bad_amount): The amount is wrong." in caplog.text


def test_ctrl_c_ends_live_updates_and_then_stops_uvicorn():
    calls, before = [], signal.getsignal(signal.SIGINT)
    try:
        signal.signal(signal.SIGINT, lambda *_: calls.append("uvicorn"))
        shutdown.listen_for_stop()
        assert not shutdown.stopping.is_set()
        signal.raise_signal(signal.SIGINT)
        assert shutdown.stopping.is_set() and calls == ["uvicorn"]
    finally:
        signal.signal(signal.SIGINT, before)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        shutdown.stopping.clear()
