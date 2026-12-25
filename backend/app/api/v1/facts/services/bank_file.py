"""
File:    app/api/v1/facts/services/bank_file.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Loads one bank file, and says what happened to each entry.
"""
from dataclasses import dataclass, field

from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.facts.services.source_files import save_file
from app.api.v1.facts.services.statement_check import save_statements, statement_row
from app.models import User
from app.worker.day import Day
from app.worker.engine import change_now
from app.worker.pipeline import Pipeline


@dataclass
class Loaded:
    entries: int
    new: int = 0
    file_known: bool = False
    movement_ids: set[int] = field(default_factory=set)
    statement_ids: list[int] = field(default_factory=list)


def load_bank_file(user: User, kind: str, text: str, source: str) -> Loaded:
    events = read_message(kind, text, source)

    def save(pipeline: Pipeline) -> Loaded:
        day, found = pipeline.day, Loaded(sum(e.type == "cash_movement" for e in events))
        file, found.file_known = save_file(pipeline.session, text.encode(), source, kind, user.name, day.now)
        if found.file_known:
            return found  # all of it was saved together the first time
        before = {r.id for r in day.entries.rows}
        found.new = day.save_events(events, file.id)
        found.movement_ids = {r.id for r in day.entries.rows} - before
        found.statement_ids = [row.id for row in save_statements(day, events, file.id)]
        return found
    return change_now(save)


def file_details(day: Day, found: Loaded) -> dict:
    """Read after matching, because only then it is clear what counts."""
    mine = [m for m in day.movements if m.id in found.movement_ids]
    return {"file_known": found.file_known, "counted": sum(day.counts(m) for m in mine),
            "under_review": sum(m.direction == "in" and (not day.counts(m) or day.excess_left(m) > 0) for m in mine),
            "reversed": sum(m.reverses_id is not None for m in mine),
            "statements": [statement_row(day, s) for s in day.statements if s.id in found.statement_ids]}
