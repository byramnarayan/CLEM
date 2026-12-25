"""
File:    app/api/v1/proof/services/proof_run.py
Feature: Proof (9)
Purpose: Starts the tests in the background, saves their results, and finds the newest ones.
Moved:   from app/proof/service.py. Only the imports changed.
"""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.agent.services.groq_client import get_client
from app.api.v1.estimates.services.chronos_forecast import chronos
from app.api.v1.proof.services.agent_cases import CASES
from app.api.v1.proof.services.agent_score import summary
from app.api.v1.proof.services.agent_test import run_cases
from app.api.v1.proof.services.covariate_test import BY_ITSELF, due_again, open_test, run_test, test_failed
from app.api.v1.proof.services.forecast_test import compare, simple
from app.core.clock import real_now
from app.core.database import session_scope
from app.core.errors import ClemError, Conflict
from app.core.live import live
from app.models import ModelTest, User
from app.worker.engine import changing

log = logging.getLogger(__name__)
SAVED = Path(__file__).parent / "saved"
KINDS = ("forecast", "agent")
COVARIATES = "covariates"


def latest(session: Session, kind: str) -> ModelTest | None:
    return session.scalar(select(ModelTest).where(ModelTest.kind == kind).order_by(ModelTest.id.desc()).limit(1))


def shipped(kind: str) -> dict | None:
    """The result that came with the code. It is shown until this copy of CLEM runs its own test."""
    file = SAVED / f"{kind}.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


class ProofJobs:
    """One test at a time, so tests never compete for the same model."""

    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="proof")
        self._lock = threading.Lock()
        self._busy: str | None = None

    @property
    def busy(self) -> str | None:
        return self._busy

    def start(self, kind: str, user: User) -> None:
        if kind not in KINDS:
            raise ClemError("This test does not exist.", "bad_test")
        if kind == "agent" and get_client() is None:
            raise ClemError("The AI agent is off, or it has no key. So it cannot be tested.", "no_agent")
        with self._lock:
            if self._busy:
                raise Conflict("A test is already running. Please wait until it is finished.")
            self._busy = kind
        try:
            test_id = _open_test(kind, user)
        except BaseException:
            self._busy = None
            raise
        self._pool.submit(self._run, kind, test_id)

    def start_covariates(self, account_id: int, by: str) -> None:
        """More knowledge about the day, for one account, see covariate_test.py."""
        with self._lock:
            if self._busy:
                raise Conflict("A test is already running. Please wait until it is finished.")
            self._busy = COVARIATES
        try:
            test_id = open_test(account_id, by)
        except BaseException:
            self._busy = None
            raise
        self._pool.submit(self._run_covariates, test_id)

    def _run_covariates(self, test_id: int) -> None:
        try:
            run_test(test_id)
        except Exception as error:
            log.exception("The covariate test failed")
            test_failed(test_id, f"The test stopped because of an error: {type(error).__name__}.")
        finally:
            self._busy = None
            live.bump()

    def look_for_work(self) -> None:
        """An account that uses the extra knowledge is tested again every month."""
        if self._busy or not chronos.ready:
            return
        with session_scope() as session:
            account_id = due_again(session)
        if account_id is not None:
            self.start_covariates(account_id, BY_ITSELF)

    def _run(self, kind: str, test_id: int) -> None:
        try:
            {"forecast": _run_forecast, "agent": _run_agent}[kind](test_id)
        except Exception as error:
            log.exception("The %s test failed", kind)
            _save(test_id, status="failed", note=f"The test stopped because of an error: {type(error).__name__}.")
        finally:
            self._busy = None
            live.bump()


def _open_test(kind: str, user: User) -> int:
    """An unfinished agent test is continued, so no request is wasted. That includes the one that came with CLEM."""
    with changing() as session:
        test = latest(session, kind)
        go_on = test and kind == "agent" and test.status in ("stopped", "running", "failed")
        if not go_on:
            test = ModelTest(kind=kind, started_at=real_now(), run_by=user.name,
                             result=_unfinished_shipped() if kind == "agent" and test is None else {})
            session.add(test)
        test.status, test.note, test.updated_at = "running", "", real_now()
        session.flush()
        return test.id


def _unfinished_shipped() -> dict:
    saved = shipped("agent")
    return saved["result"] if saved and unfinished(saved["result"]) else {}


def unfinished(result: dict) -> bool:
    """True for an agent test with cases left. A forecast test is always complete."""
    counts = result.get("summary")
    return bool(counts) and counts["tested"] < counts["total"]


def _save(test_id: int, **changes) -> None:
    with changing() as session:
        test = session.get(ModelTest, test_id)
        for name, value in changes.items():
            setattr(test, name, value)
        test.updated_at = real_now()


def _run_forecast(test_id: int) -> None:
    forecasts = simple() | ({chronos.name: chronos.forecast} if chronos.ready else {})
    note = "" if chronos.ready else f"Chronos was not tested. {chronos.problem or 'It is still loading'}."
    _save(test_id, status="finished", result=compare(forecasts), note=note)


def _run_agent(test_id: int) -> None:
    with session_scope() as session:
        done = session.get(ModelTest, test_id).result.get("cases", [])
    known = {c.key for c in CASES}
    done = [r for r in done if r["key"] in known]

    def save(rows: list[dict]) -> None:
        _save(test_id, result={"cases": rows, "summary": summary(rows)})

    complete = run_cases(get_client(), done, save)
    _save(test_id, status="finished" if complete else "stopped",
          note="" if complete else "The AI service has no requests left for now. Run the test again later to go on.")


proof_jobs = ProofJobs()
