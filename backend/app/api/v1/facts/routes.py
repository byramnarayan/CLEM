"""
File:    app/api/v1/facts/routes.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Load your own data from a CSV or Excel file, and look at what was loaded, held or refused.
Moved:   from app/api/routes/uploads.py. Only the imports changed.
"""
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from app.api.deps import CurrentUser
from app.api.schemas.requests import Answer
from app.api.v1.cases.services.opening_question import answer_entry
from app.api.v1.cases.services.review import answer_match
from app.api.v1.cases.services.roles import may, need
from app.api.v1.facts.schemas import (
    BankFile,
    EntryAnswer,
    EntryFilters,
    RowFilters,
    RowFix,
    RowsDismissed,
    StatementAnswer,
)
from app.api.v1.facts.services.bank_file import file_details, load_bank_file
from app.api.v1.facts.services.entry_list import list_entries, show_entry
from app.api.v1.facts.services.quarantine import list_rows
from app.api.v1.facts.services.readers.base import BadMessage
from app.api.v1.facts.services.readers.file_upload import check_file, dismiss, fix_row, load_file
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.problems import BadFile
from app.api.v1.facts.services.readers.upload.read_file import MOST_BYTES
from app.api.v1.facts.services.readers.upload.sample_pack import sample_pack
from app.api.v1.facts.services.readers.upload.samples import sample
from app.api.v1.facts.services.source_files import list_files
from app.api.v1.facts.services.statement_check import answer_statement, list_statements
from app.api.v1.settings.services.reference_changes import read_known
from app.core.database import read_together
from app.core.errors import ClemError, NotFound
from app.worker.day import Day
from app.worker.engine import change_now, read_clock

router = APIRouter(prefix="/uploads", tags=["Uploads"])

TYPES = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
Name = Query(max_length=200)


@router.get("/sample-pack")
def pack(user: CurrentUser) -> Response:
    """One zip with files for a new bank, an account, its history, a plan with two mistakes, and bank movements."""
    clock, known = read_together(read_clock, read_known)
    return Response(sample_pack(clock["now"], known.calendars), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="clem_sample_pack.zip"'})


@router.get("/samples/{file_name}")
def sample_file(file_name: str, user: CurrentUser) -> Response:
    """For example expected_flows.csv or bank_movements.xlsx, with today's demo date in it."""
    kind, _, ending = file_name.partition(".")
    if kind not in KINDS or ending not in TYPES:
        raise NotFound("This sample file")
    data = sample(kind, ending, read_together(read_clock)[0]["now"])
    return Response(data, media_type=TYPES[ending],
                    headers={"Content-Disposition": f'attachment; filename="clem_{kind}.{ending}"'})


@router.post("/check")
async def check(request: Request, user: CurrentUser, kind: str, number_format: str, name: str = Name) -> dict:
    """The file is the body of the request. Every problem is listed, and nothing is saved."""
    need(user, "load_files")
    return await run_in_threadpool(check_file, kind, name, await _body(request), number_format)


@router.post("/load")
async def load(request: Request, user: CurrentUser, kind: str, number_format: str, name: str = Name) -> dict:
    """A plan, bank movements or history: the good rows are saved, and a bad row waits in quarantine. Accounts, banks
    and aliases: all rows or none, and a senior must approve them. Loading the same file twice is safe."""
    need(user, "load_files")
    return await run_in_threadpool(load_file, kind, name, await _body(request), number_format, user.name,
                                   user)


@router.get("/files")
def files(user: CurrentUser) -> dict:
    """Every file that was loaded: who, when, its fingerprint and its counts."""
    return {"files": read_together(list_files)[0]}


@router.get("/quarantine")
def quarantine(filters: Annotated[RowFilters, Query()], user: CurrentUser) -> dict:
    found = read_together(lambda session: list_rows(session, **filters.model_dump()))[0]
    return {**found, "may_answer": may(user, "load_files")}


@router.post("/quarantine/{row_id}/fix")
def fix(row_id: int, body: RowFix, user: CurrentUser) -> dict:
    """The corrected row passes every check, or it keeps waiting and its problems come back."""
    need(user, "load_files")
    return fix_row(row_id, body.values, user.name)


@router.post("/quarantine/dismiss")
def dismiss_waiting(body: RowsDismissed, user: CurrentUser) -> dict:
    need(user, "load_files")
    return {"dismissed": dismiss(body.ids, body.reason, user.name)}


async def _body(request: Request) -> bytes:
    """Stops reading as soon as the file is too large."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > MOST_BYTES:
            raise BadFile("The file is larger than 5 MB. Split it into smaller files.")
    return bytes(data)


feeds_router = APIRouter(tags=["Overview"])  # /feeds and /bank-files have no prefix


def _today() -> Day:
    return Day(None, read_together(read_clock)[0]["now"])


def _held(day: Day) -> list[dict]:
    return [h.shown(day.reference.accounts[h.movement.account_id]) for h in day.held.values()]


@feeds_router.get("/feeds")
def feeds(user: CurrentUser) -> dict:
    day = _today()
    return {"now": day.now, "feeds": [{
        "id": f.id, "by_file": f.by_file, "code": f.code, "name": f.name,
        "state": f.state, "last_signal": f.last_heartbeat,
        "limit_minutes": f.limit_minutes,
        "accounts": [a.name for a in day.reference.accounts.values() if a.feed_id == f.id],
    } for f in day.feeds.values()], "held": _held(day)}


@feeds_router.post("/bank-files")
def bank_file(body: BankFile, user: CurrentUser, details: bool = False) -> dict:
    """Read a real bank file: camt.052, camt.053, camt.054, MT940 or MT950. Reading it twice is safe.
    Entries that do not count today are saved and listed in `held`, with the reason. `details` adds what happened to
    the other entries, and the result of the statement check."""
    need(user, "load_files")
    try:
        found = load_bank_file(user, body.format, body.text, body.source)
    except BadMessage as error:
        raise ClemError(str(error), "bad_message") from error
    day = _today()
    held = [row for row in _held(day) if row["id"] in found.movement_ids]
    answer = {"entries": found.entries, "new": found.new, "already_known": found.entries - found.new,
              **({"held": held} if held else {})}
    return answer | file_details(day, found) if details else answer


@feeds_router.get("/entries")
def entries(filters: Annotated[EntryFilters, Query()], user: CurrentUser) -> dict:
    clock, page = read_together(read_clock, lambda session: list_entries(session, filters))
    return {"now": clock["now"], **page}


@feeds_router.get("/entries/{entry_id}")
def entry(entry_id: int, user: CurrentUser) -> dict:
    return show_entry(_today(), user, entry_id)


@feeds_router.post("/entries/{entry_id}/answer")
def answer(entry_id: int, body: EntryAnswer, user: CurrentUser) -> dict:
    change_now(lambda p: answer_entry(p, user, entry_id, body.answer, body.reason, body.version, body.booking_date))
    return show_entry(_today(), user, entry_id)


@feeds_router.post("/matches/{match_id}/answer")
def match_answer(match_id: int, body: Answer, user: CurrentUser) -> dict:
    """Accept or refuse a suggested match. Only an accepted one counts as cash."""
    change_now(lambda p: answer_match(p, user, match_id, body.approve, body.reason))
    return {"ok": True}


@feeds_router.get("/statements")
def statements(user: CurrentUser) -> dict:
    day = _today()
    return {"now": day.now, "may_answer": may(user, "check_statement"), "statements": list_statements(day)}


@feeds_router.post("/statements/{statement_id}/answer")
def statement_answer(statement_id: int, body: StatementAnswer, user: CurrentUser) -> dict:
    change_now(lambda p: answer_statement(p.day, user, statement_id, body.reason))
    return statements(user)
