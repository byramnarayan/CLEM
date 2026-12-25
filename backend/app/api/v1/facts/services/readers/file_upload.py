"""
File:    app/api/v1/facts/services/readers/file_upload.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Checks a file, and loads it when every row is right. Both use the same checks.
Moved:   from app/facts/upload/service.py. Only the imports changed.
"""
from sqlalchemy import select

from app.api.v1.facts.services.readers.upload.check import SOURCE, Checked, check_rows
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.numbers import FORMATS
from app.api.v1.facts.services.readers.upload.read_file import Row, read_rows
from app.api.v1.facts.services.source_files import save_file
from app.api.v1.simulator.services.uploads import will_settle
from app.core.database import read_together
from app.core.errors import ClemError
from app.models import Event
from app.worker.day import Day
from app.worker.engine import change_now, read_clock
from app.worker.pipeline import Pipeline

MOST_PROBLEMS = 200  # shown on the screen; the total is always given


def check_file(kind: str, name: str, data: bytes, number_format: str) -> dict:
    """Nothing is saved."""
    rows = _open(kind, name, data, number_format)
    clock, loaded = read_together(read_clock, _loaded)
    day = Day(None, clock["now"])
    return _answer(check_rows(kind, rows, number_format, day, loaded), loaded)


def load_file(kind: str, name: str, data: bytes, number_format: str, by: str = "CLEM") -> dict:
    """All rows or none. The checks run again here, because the day may have moved since the first check."""
    rows = _open(kind, name, data, number_format)

    def save(pipeline: Pipeline) -> dict:
        loaded = _loaded(pipeline.session)
        checked = check_rows(kind, rows, number_format, pipeline.day, loaded)
        if checked.problems:
            return _answer(checked, loaded)
        file, _ = save_file(pipeline.session, data, name, f"csv {kind}", by, pipeline.day.now)
        new = pipeline.day.save_events(checked.events, file.id)
        will_settle(pipeline.session, [e.payload for e in checked.events
                                       if e.type == "expected_flow" and e.message_id not in loaded])
        # A bank message may have brought a row before, so only the saved rows are new.
        return _answer(checked, loaded) | {"new": new, "already_known": len(checked.events) - new, "saved": True}

    return change_now(save)


def _open(kind: str, name: str, data: bytes, number_format: str) -> list[Row]:
    if kind not in KINDS or number_format not in FORMATS:
        raise ClemError("Choose what the file holds, and its number format.", "bad_choice")
    return read_rows(name, data, KINDS[kind])


def _loaded(session) -> dict[str, dict]:
    return dict(session.execute(select(Event.message_id, Event.payload).where(Event.source == SOURCE)).all())


def _answer(checked: Checked, loaded: dict[str, dict]) -> dict:
    known = sum(e.message_id in loaded for e in checked.events)
    return {"rows": checked.rows, "problem_count": len(checked.problems),
            "problems": [p.shown() for p in checked.problems[:MOST_PROBLEMS]],
            "new": len(checked.events) - known, "already_known": known, "saved": False}
