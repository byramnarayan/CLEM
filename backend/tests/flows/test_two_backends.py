"""Spec test 47: two real backend processes share one database, and both approve at the same moment."""
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select, text

from app.core.database import session_scope
from app.models import ExpectedFlow, SimEvent
from tests.flows.clean_day import start_clean_day
from tests.flows.test_second_payment import TWO_PAYMENTS

BACKEND = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as place:
        place.bind(("127.0.0.1", 0))
        return place.getsockname()[1]


@pytest.fixture
def two_backends(demo):
    start_clean_day(demo, TWO_PAYMENTS)
    demo.go("13:30")
    started, addresses = [], []
    try:
        for _ in range(2):  # one after the other, so the start itself is not part of the race
            port = _free_port()
            started.append(subprocess.Popen(
                [sys.executable, "-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=BACKEND, env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            addresses.append(f"http://127.0.0.1:{port}")
            _wait_until(lambda: _answers(addresses[-1]), 240)  # a busy computer starts it slowly
        yield addresses
    finally:
        for process in started:
            process.kill()
            process.wait()


def _answers(address: str) -> bool:
    try:
        return httpx.get(f"{address}/api/health", timeout=2).is_success
    except httpx.HTTPError:
        return False


def _wait_until(ready, seconds: float) -> None:
    ends = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < ends, "It took too long"
        time.sleep(0.05)


def _person(address: str, name: str) -> httpx.Client:
    person = httpx.Client(base_url=address, timeout=60)
    person.post("/api/auth/login", json={"username": name, "password": "clem-demo"}).raise_for_status()
    return person


def _waiting() -> int:
    with session_scope() as session:
        return session.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                                   "AND wait_event_type = 'Lock'"))


def test_47_two_backends_approve_at_once(demo, two_backends):
    case = next(c for c in demo.cases("late_receipt") if "Marlow" in c.title)
    path = f"/api/cases/{case.id}"
    treasurer = _person(two_backends[0], "treasurer")
    version = treasurer.get(path).json()["card"]["version"]
    treasurer.post(f"{path}/propose", json={"card_version": version, "option": "borrow"}).raise_for_status()
    checkers = [_person(address, "checker") for address in two_backends]
    shown = [c.get(path).json() for c in checkers]
    body = {"approve": True, "card_version": shown[0]["card"]["version"]}
    address = f"{path}/proposals/{shown[0]['can']['answer']}/answer"

    with ThreadPoolExecutor(2) as pool:
        # Nobody can write history until both backends have read the open proposal, or wait for their turn.
        with session_scope() as gate:
            gate.execute(text("LOCK TABLE clem.case_event, clem.proposal IN SHARE MODE"))
            asked = [pool.submit(c.post, address, json=body) for c in checkers]
            _wait_until(lambda: _waiting() >= 2, 30)
        answers = sorted(a.result().status_code for a in asked)

    assert answers == [200, 409]
    assert demo.moves(case).count("approved") == 1
    with session_scope() as session:
        assert session.scalar(select(func.count(ExpectedFlow.id)).where(ExpectedFlow.kind == "funding")) == 1
        assert session.scalar(select(func.count(SimEvent.id)).where(SimEvent.label == f"CLEM-{case.id}-FUND-1")) == 1
