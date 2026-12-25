"""
File:    app/api/v1/facts/services/readers/file_upload.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Checks a file, and loads it. Both use the same checks. For a plan, bank movements and history the good rows
         load, and a bad row waits in quarantine. Accounts, banks and aliases load all together or not at all.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services import quarantine
from app.api.v1.facts.services.readers.history_store import loaded_history, same_history, save_history
from app.api.v1.facts.services.readers.upload.check import SOURCE, Checked, check_rows
from app.api.v1.facts.services.readers.upload.columns import (
    HISTORY_KINDS,
    KINDS,
    PAYMENT_CHANGE,
    REFERENCE_KINDS,
)
from app.api.v1.facts.services.readers.upload.numbers import FORMATS
from app.api.v1.facts.services.readers.upload.problems import RowProblem
from app.api.v1.facts.services.readers.upload.read_file import Row, read_rows
from app.api.v1.facts.services.readers.upload.reference_rows import Records, check_reference
from app.api.v1.facts.services.source_files import save_file
from app.api.v1.facts.services.waiting_rows import read_waiting
from app.api.v1.settings.services.reference_changes import propose, read_known
from app.api.v1.simulator.services.uploads import will_settle
from app.core.database import read_together
from app.core.errors import ClemError
from app.models import Event, SourceFile, User
from app.reference_cache import reference_cache
from app.worker.day import Day
from app.worker.engine import change_now, changing, read_clock
from app.worker.pipeline import Pipeline

MOST_PROBLEMS = 200  # shown on the screen; the total is always given


@dataclass(frozen=True)
class Upload:
    kind: str
    name: str
    data: bytes
    number_format: str
    rows: list[Row]


def check_file(kind: str, name: str, data: bytes, number_format: str) -> dict:
    """Nothing is saved."""
    file = _open(kind, name, data, number_format)
    if kind in REFERENCE_KINDS:
        clock, known = read_together(read_clock, read_known)
        return _reference_answer(check_reference(kind, file.rows, number_format, known, clock["now"]))
    clock, loaded = read_together(read_clock, lambda session: _loaded(session, kind))
    day = Day(None, clock["now"])
    return _answer(check_rows(kind, file.rows, number_format, day, loaded, _same(kind)), loaded)


def load_file(kind: str, name: str, data: bytes, number_format: str, by: str = "CLEM",
              user: User | None = None) -> dict:
    """The checks run again here, because the day may have moved since the first check."""
    file = _open(kind, name, data, number_format)
    if kind in REFERENCE_KINDS:
        if user is None:
            raise ClemError("CLEM must know who loads accounts, banks and aliases.", "no_user")
        return load_reference(kind, file.rows, number_format, user, file)
    return change_now(lambda pipeline: _load_rows(pipeline, file, by))


# --- plan, bank movements and history: the good rows load ---


def _load_rows(pipeline: Pipeline, upload: Upload, by: str) -> dict:
    session, kind, now = pipeline.session, upload.kind, pipeline.day.now
    loaded = _loaded(session, kind)
    checked = check_rows(kind, upload.rows, upload.number_format, pipeline.day, loaded, _same(kind))
    if nothing_right(checked):
        return _answer(checked, loaded)
    file, known = save_file(session, upload.data, upload.name, f"csv {kind}", by, now)
    new = _save_good(pipeline, kind, checked, loaded, file)
    fresh = [e for e in checked.events if e.message_id not in loaded]
    cleared = quarantine.clear_corrected(session, kind, fresh, by, now, file)
    quarantine.add_bad_rows(session, kind, checked.bad, file, upload.number_format, by, now)
    if not known:
        file.rows_read, file.rows_loaded, file.rows_quarantined = checked.rows, len(checked.events), len(checked.bad)
        file.kept = kind in HISTORY_KINDS
    session.flush()
    pipeline.day.waiting_rows = read_waiting(session)
    # A bank message may have brought a row before, so only the saved rows are new.
    return _answer(checked, loaded) | {"new": new, "already_known": len(checked.events) - new, "saved": True,
                                       "cleared": cleared}


def nothing_right(checked: Checked) -> bool:
    """A wrong number format or a wrong kind of file. A person must look at it before hundreds of rows wait."""
    return checked.rows > 1 and len(checked.bad) == checked.rows


def _save_good(pipeline: Pipeline, kind: str, checked: Checked, loaded: dict[str, dict], file: SourceFile) -> int:
    day, new = pipeline.day, [e for e in checked.events if e.message_id not in loaded]
    if kind in HISTORY_KINDS:
        for account_id in save_history(pipeline.session, kind, new):
            day.forecasts.pop(account_id, None)  # a new one is made in this step
        if new:
            day.reference_changed()
        return len(new)
    count = day.save_events(checked.events, file.id)
    will_settle(pipeline.session, [e.payload for e in new if e.type == "expected_flow"])
    return count


def fix_row(row_id: int, values: dict[str, str], by: str) -> dict:
    """A corrected row from the screen. It passes every check, or it keeps waiting and nothing is saved."""

    def save(pipeline: Pipeline) -> dict:
        session, day = pipeline.session, pipeline.day
        waiting = quarantine.waiting_row(session, row_id)
        row = quarantine.corrected_row(waiting, values)
        loaded = _loaded(session, waiting.kind)
        checked = check_rows(waiting.kind, [row], waiting.number_format, day, loaded, _same(waiting.kind))
        if checked.problems:
            return _answer(checked, loaded)
        new = _save_good(pipeline, waiting.kind, checked, loaded, session.get(SourceFile, waiting.file_id))
        quarantine.end_corrected(waiting, row, by, day.now)
        session.flush()
        day.waiting_rows = read_waiting(session)
        return _answer(checked, loaded) | {"new": new, "saved": True, "cleared": 1}

    return change_now(save)


def dismiss(ids: list[int], reason: str, by: str) -> int:
    def save(pipeline: Pipeline) -> int:
        count = quarantine.dismiss_rows(pipeline.session, ids, reason, by, pipeline.day.now)
        pipeline.session.flush()
        pipeline.day.waiting_rows = read_waiting(pipeline.session)
        return count

    return change_now(save)


# --- accounts, banks and aliases: all rows or none, and a second person must agree ---


def load_reference(kind: str, rows: list[Row], number_format: str, user: User, upload: Upload | None = None) -> dict:
    """Without a file, the row comes from the screen."""
    if kind == "holidays":
        need(user, "load_holidays")
    with changing() as session:
        now: datetime = read_clock(session)["now"]
        known = read_known(session)
        found = check_reference(kind, rows, number_format, known, now, whole=upload is not None)
        if found.problems:
            return _reference_answer(found)
        file = None
        if upload:
            file, seen = save_file(session, upload.data, upload.name, f"csv {kind}", user.name, now)
            file.kept = True
            if not seen:
                file.rows_read, file.rows_loaded, file.rows_quarantined = len(rows), len(rows), 0
        propose(session, kind, found, known, user, file)
        if found.new:
            reference_cache.changed(session)
        return _reference_answer(found) | {"saved": True}


def screen_row(kind: str, values: dict[str, str]) -> list[Row]:
    if kind not in REFERENCE_KINDS:
        raise ClemError("Choose what you want to add or change.", "bad_choice")
    columns = PAYMENT_CHANGE if kind == "payments" else KINDS[kind]
    return [Row(1, {c.name: str(values.get(c.name, "")).strip() for c in columns})]


def _open(kind: str, name: str, data: bytes, number_format: str) -> Upload:
    if kind not in KINDS or number_format not in FORMATS:
        raise ClemError("Choose what the file holds, and its number format.", "bad_choice")
    return Upload(kind, name, data, number_format, read_rows(name, data, KINDS[kind]))


def _same(kind: str):
    return same_history if kind in HISTORY_KINDS else None


def _loaded(session: Session, kind: str) -> dict[str, dict]:
    if kind in HISTORY_KINDS:
        return loaded_history(session, kind)
    return dict(session.execute(select(Event.message_id, Event.payload).where(Event.source == SOURCE)).all())


def _problems(found: list[RowProblem]) -> dict:
    return {"problem_count": len(found), "problems": [p.shown() for p in found[:MOST_PROBLEMS]]}


def _answer(checked: Checked, loaded: dict[str, dict]) -> dict:
    known = sum(e.message_id in loaded for e in checked.events)
    return {"rows": checked.rows, **_problems(checked.problems), "new": len(checked.events) - known,
            "already_known": known, "saved": False, "quarantined": len(checked.bad), "needs_answer": checked.held,
            "refused": nothing_right(checked), "waits_for_approval": 0, "cleared": 0}


def _reference_answer(found: Records) -> dict:
    return {"rows": found.rows, **_problems(found.problems), "new": len(found.new),
            "already_known": found.already_known, "saved": False, "quarantined": 0, "needs_answer": 0,
            "refused": bool(found.problems), "waits_for_approval": 0 if found.problems else len(found.new),
            "cleared": 0}
