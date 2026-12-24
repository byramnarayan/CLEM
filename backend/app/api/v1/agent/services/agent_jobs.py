"""
File:    app/api/v1/agent/services/agent_jobs.py
Feature: AI agent (6)
Purpose: Runs the agent in the background, so no screen or decision ever waits for it.
Moved:   from app/agent/jobs.py. Only the imports changed.
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from app.api.v1.agent.services.investigator import investigate
from app.api.v1.agent.services.replies import CATEGORIES, read_reply
from app.api.v1.agent.services.tools.snapshot import take_snapshot
from app.api.v1.cases.services.history import record
from app.core.database import session_scope
from app.models import BankMessage, Case, ExpectedFlow, Investigation
from app.reference_cache import reference_cache
from app.worker.engine import changing, read_clock

log = logging.getLogger(__name__)


class AgentJobs:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="agent")
        self._busy: set[int] = set()
        self._lock = threading.Lock()
        self._finding = threading.Lock()

    def is_busy(self, case_id: int) -> bool:
        return case_id in self._busy

    def ask(self, case_id: int) -> bool:
        """Start an investigation. Returns False when one is already running for this case."""
        with self._lock:
            if case_id in self._busy:
                return False
            self._busy.add(case_id)
        self._pool.submit(self._run, case_id)
        return True

    def look_for_work(self) -> None:
        self._pool.submit(self._find)

    def _run(self, case_id: int) -> None:
        try:
            run_investigation(case_id)
        except Exception:
            log.exception("The investigation of case %d failed", case_id)
        finally:
            with self._lock:
                self._busy.discard(case_id)

    def _find(self) -> None:
        """New bank replies, and new critical cases that nobody has looked into."""
        try:
            with self._finding:  # one at a time, so that no reply is read twice
                read_new_replies()
            with session_scope() as session:
                waiting = select(Case.id).where(
                    Case.critical, Case.step != "closed",
                    Case.type.in_(("late_receipt", "wrong_amount")),
                    ~select(Investigation.id).where(Investigation.case_id == Case.id).exists())
                found = list(session.scalars(waiting))
            for case_id in found:
                self.ask(case_id)
        except Exception:
            log.exception("Looking for agent work failed")


def run_investigation(case_id: int) -> None:
    shot = take_snapshot(case_id)
    report = investigate(shot)
    with changing() as session:
        case = session.get(Case, case_id)
        if case is None or case.key != shot.case.key or case.opened_at != shot.case.opened_at:
            return  # the demo day was reset while the agent was working
        now = read_clock(session)["now"]
        session.add(Investigation(
            case_id=case_id, made_at=now, mode=report.mode, model=report.model, cause=report.cause,
            claims=report.claims, rejected_claims=report.rejected, draft=report.draft,
            tool_calls=report.tool_calls, records=report.records, seconds=report.seconds, note=report.note))
        who = "AI agent" if report.mode == "agent" else "Fixed template"
        record(session, case, "investigated", who, now, report.cause,
               sorted({r for c in report.claims for r in c["records"]}))


def read_new_replies() -> None:
    with session_scope() as session:
        rows = list(session.scalars(select(BankMessage).where(BankMessage.category.is_(None))))
        names = [p.name for p in reference_cache.get(session).parties.values()]
    for row in rows:
        category, by = read_reply(row.text, names)
        with changing() as session:
            message = session.get(BankMessage, row.id)
            if message is None or message.event_id != row.event_id or message.category is not None:
                continue
            message.category, message.category_by = category, by
            now = read_clock(session)["now"]
            for case in _cases_about(session, message.counterparty_id):
                record(session, case, "bank_reply", by, now,
                       f"The bank answered. {CATEGORIES[category]}. Please read the message to check.",
                       [f"EV-{message.event_id}"])


def _cases_about(session, party_id: int | None) -> list[Case]:
    return list(session.scalars(
        select(Case).join(ExpectedFlow, ExpectedFlow.id == Case.expected_id)
        .where(Case.step != "closed", ExpectedFlow.counterparty_id == party_id)))


agent_jobs = AgentJobs()
