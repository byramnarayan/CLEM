"""
File:    app/api/v1/facts/routes.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Load your own data from a CSV or Excel file.
Moved:   from app/api/routes/uploads.py. Only the imports changed.
"""
from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from app.api.deps import CurrentUser
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.schemas import BankFile
from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent
from app.api.v1.facts.services.readers.file_upload import check_file, load_file
from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.problems import BadFile
from app.api.v1.facts.services.readers.upload.read_file import MOST_BYTES
from app.api.v1.facts.services.readers.upload.samples import sample
from app.core.database import read_together
from app.core.errors import ClemError, NotFound
from app.worker.day import Day
from app.worker.engine import change_now, read_clock

router = APIRouter(prefix="/uploads", tags=["Uploads"])

TYPES = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
Name = Query(max_length=200)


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
    """Saves every row, or no row when one has a problem. Loading the same file twice is safe."""
    need(user, "load_files")
    return await run_in_threadpool(load_file, kind, name, await _body(request), number_format)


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
        "id": f.id, "code": f.code, "name": f.name, "state": f.state, "last_signal": f.last_heartbeat,
        "limit_minutes": f.limit_minutes,
        "accounts": [a.name for a in day.reference.accounts.values() if a.feed_id == f.id],
    } for f in day.feeds.values()], "held": _held(day)}


@feeds_router.post("/bank-files")
def bank_file(body: BankFile, user: CurrentUser) -> dict:
    """Read a real bank file: camt.052, camt.053, camt.054, MT940 or MT950. Reading it twice is safe.
    Entries that do not count today are saved and listed in `held`, with the reason."""
    need(user, "load_files")
    try:
        events = read_message(body.format, body.text, body.source)
        new, held = change_now(lambda pipeline: _save(pipeline.day, events))
    except BadMessage as error:
        raise ClemError(str(error), "bad_message") from error
    return {"entries": len(events), "new": new, "already_known": len(events) - new,
            **({"held": held} if held else {})}


def _save(day: Day, events: list[NormalEvent]) -> tuple[int, list[dict]]:
    before = {h.movement.id for h in day.held.values()}
    new = day.save_events(events)
    return new, [h for h in _held(day) if h["id"] not in before]
