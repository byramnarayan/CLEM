"""
File:    app/api/v1/facts/services/quarantine.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The rows that CLEM could not read safely: save them, show them, and end them with a corrected row or a reason.
         They never become cash here. A corrected row goes through the same checks as every other row.
"""
from collections.abc import Iterable
from datetime import date, datetime, time

from sqlalchemy import ColumnElement, Text, cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.common import need_reason
from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.upload.check import BadRow, row_key
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.numbers import write_number
from app.api.v1.facts.services.readers.upload.read_file import Row
from app.api.v1.facts.services.waiting_rows import CORRECTED, DISMISSED, REPLACED, WAITING
from app.core.errors import Conflict, NotFound
from app.models import QuarantineRow, SourceFile

LONGEST_VALUE = 200
MOST_SHOWN = 500


def add_bad_rows(session: Session, kind: str, bad: list[BadRow], file: SourceFile, number_format: str, by: str,
                 now: datetime) -> int:
    """The same bad row again changes nothing. Another version of it takes the place of the one that waits."""
    before: dict[str, list[QuarantineRow]] = {}
    for old in session.scalars(select(QuarantineRow).where(
            QuarantineRow.kind == kind, QuarantineRow.key.in_({b.key for b in bad})).order_by(QuarantineRow.id)):
        before.setdefault(old.key, []).append(old)
    added = 0
    for item in bad:
        values, same_key = _as_text(item.row, kind, number_format), before.setdefault(item.key, [])
        if any(old.values == values for old in same_key):
            continue
        for old in same_key if item.key else []:
            if old.state == WAITING and old.file_id != file.id:
                _end(old, REPLACED, by, now, f"Another version of this row came in {file.name}.")
        row = QuarantineRow(
            file_id=file.id, kind=kind, line=item.row.number, key=item.key, values=values, number_format=number_format,
            problems=[{"column": p.column, "value": p.value[:LONGEST_VALUE], "fix": p.fix} for p in item.problems],
            accounts=list(item.accounts), state=WAITING, made_at=now)
        session.add(row)
        same_key.append(row)
        added += 1
    return added


def clear_corrected(session: Session, kind: str, new: Iterable[NormalEvent], by: str, now: datetime,
                    file: SourceFile) -> int:
    """A right version of the row was loaded, so the wrong one does not wait any more."""
    came = {key: event for event in new if (key := row_key(event))}
    if not came:
        return 0
    cleared = 0
    for old in session.scalars(select(QuarantineRow).where(
            QuarantineRow.kind == kind, QuarantineRow.state == WAITING, QuarantineRow.key.in_(came))):
        account = came[old.key].payload.get("account")
        if account is None or not old.accounts or account in old.accounts:
            _end(old, CORRECTED, by, now, f"A corrected row came in {file.name}.")
            cleared += 1
    return cleared


def _end(row: QuarantineRow, state: str, by: str, now: datetime, reason: str) -> None:
    row.state, row.answered_by, row.answered_at, row.reason = state, by, now, reason[:400]


def waiting_row(session: Session, row_id: int) -> QuarantineRow:
    row = session.get(QuarantineRow, row_id, with_for_update=True)
    if row is None:
        raise NotFound("This row")
    if row.state != WAITING:
        raise Conflict("Someone already answered this row.", "answered")
    return row


def corrected_row(row: QuarantineRow, values: dict[str, str]) -> Row:
    """What the person typed, only for the columns of this kind of file."""
    names = [c.name for c in KINDS[row.kind]]
    return Row(row.line, {name: values.get(name, row.values.get(name, "")).strip()[:LONGEST_VALUE] for name in names})


def end_corrected(row: QuarantineRow, corrected: Row, by: str, now: datetime) -> None:
    row.corrected = dict(corrected.values)
    _end(row, CORRECTED, by, now, "Corrected on the screen, and loaded.")


def dismiss_rows(session: Session, ids: list[int], reason: str, by: str, now: datetime) -> int:
    """The row stays in the list, with the reason."""
    reason = need_reason(reason)
    for number in sorted(set(ids)):
        _end(waiting_row(session, number), DISMISSED, by, now, reason)
    return len(set(ids))


def list_rows(session: Session, state: str = "", kind: str = "", account: str = "", file_id: int | None = None,
              search: str = "") -> dict:
    where: list[ColumnElement[bool]] = []
    if state:
        where.append(QuarantineRow.state == state)
    if kind:
        where.append(QuarantineRow.kind == kind)
    if account:
        where.append(QuarantineRow.accounts.contains([account]))
    if file_id is not None:
        where.append(QuarantineRow.file_id == file_id)
    if words := search.strip():  # a reason, or a value of the row
        where.append(or_(cast(QuarantineRow.problems, Text).icontains(words, autoescape=True),
                         cast(QuarantineRow.values, Text).icontains(words, autoescape=True)))
    total = session.scalar(select(func.count(QuarantineRow.id)).where(*where))
    rows = session.execute(select(QuarantineRow, SourceFile.name, SourceFile.loaded_by)
                           .join(SourceFile, SourceFile.id == QuarantineRow.file_id).where(*where)
                           .order_by(QuarantineRow.file_id.desc(), QuarantineRow.line, QuarantineRow.id)
                           .limit(MOST_SHOWN))
    return {"total": total, "rows": [_shown(*row) for row in rows]}


def _shown(row: QuarantineRow, file_name: str, loaded_by: str) -> dict:
    return {"id": row.id, "file_id": row.file_id, "file": file_name, "loaded_by": loaded_by, "kind": row.kind,
            "line": row.line, "accounts": row.accounts, "number_format": row.number_format, "state": row.state,
            "made_at": row.made_at, "problems": row.problems, "corrected": row.corrected,
            "answered_by": row.answered_by, "answered_at": row.answered_at, "reason": row.reason,
            "values": [{"column": c.name, "help": c.help, "required": c.required, "value": row.values.get(c.name, "")}
                       for c in KINDS[row.kind]]}


def _as_text(row: Row, kind: str, number_format: str) -> dict[str, str]:
    """What the file said, as plain text. A formula is never run."""
    return {c.name: _plain(row.values.get(c.name), c.name, number_format)[:LONGEST_VALUE] for c in KINDS[kind]}


def _plain(value: object, column: str, number_format: str) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        day, clock = value.date().isoformat(), value.strftime("%H:%M")
        if column in ("time", "half_hour"):
            return clock
        # Excel gives a date without a time as midnight. It must not look like a real time.
        return day if column == "date" or clock == "00:00" else f"{day} {clock}"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, int | float) and not isinstance(value, bool):
        return write_number(value, number_format)
    return "".join(c for c in str(value).strip() if c.isprintable())
