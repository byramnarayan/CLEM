"""Cash position, bank feeds, live updates and bank files."""
import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.api.deps import CurrentUser
from app.api.v1.cases.services.roles import need
from app.api.v1.estimates.services.chronos_forecast import chronos
from app.api.v1.facts.schemas import BankFile
from app.api.v1.facts.services.readers.base import BadMessage
from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.views.position import position_view
from app.core.config import get_settings
from app.core.database import read_together
from app.core.errors import ClemError
from app.core.live import live
from app.core.shutdown import stopping
from app.worker.day import Day
from app.worker.engine import change_now, read_clock

router = APIRouter(tags=["Overview"])


def _today() -> Day:
    return Day(None, read_together(read_clock)[0]["now"])


@router.get("/position")
def position(user: CurrentUser) -> dict:
    return position_view(_today())


@router.get("/feeds")
def feeds(user: CurrentUser) -> dict:
    day = _today()
    return {"now": day.now, "feeds": [{
        "id": f.id, "code": f.code, "name": f.name, "state": f.state, "last_signal": f.last_heartbeat,
        "limit_minutes": f.limit_minutes,
        "accounts": [a.name for a in day.reference.accounts.values() if a.feed_id == f.id],
    } for f in day.feeds.values()]}


@router.post("/bank-files")
def bank_file(body: BankFile, user: CurrentUser) -> dict:
    """Read a real bank file: camt.052, camt.053, camt.054, MT940 or MT950. Reading it twice is safe."""
    need(user, "load_files")
    try:
        events = read_message(body.format, body.text, body.source)

        new = change_now(lambda pipeline: pipeline.day.save_events(events))
    except BadMessage as error:
        raise ClemError(str(error), "bad_message") from error
    return {"entries": len(events), "new": new, "already_known": len(events) - new}


@router.get("/live")
async def live_updates(request: Request, user: CurrentUser) -> StreamingResponse:
    """Sends a short line whenever something changes, so screens refresh by themselves."""

    async def lines():
        last, quiet = -1, 0.0
        while not stopping.is_set() and not await request.is_disconnected():
            if live.value != last:
                last, quiet = live.value, 0.0
                yield f"data: {json.dumps({'version': last})}\n\n"
            elif quiet >= 15:
                quiet = 0.0
                yield ": still here\n\n"
            await asyncio.sleep(0.4)
            quiet += 0.4

    return StreamingResponse(lines(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/health")
def health() -> dict:
    """For monitoring. It says what works, and never shows secrets."""
    settings = get_settings()
    try:
        read_together(lambda session: session.execute(text("SELECT 1")).scalar())
        database = "ok"
    except Exception:
        database = "not reachable"
    return {
        "database": database,
        "agent": "ready" if settings.agent_enabled and settings.groq_keys else "off, using the template",
        "agent_keys": len(settings.groq_keys),
        "forecast": chronos.name if chronos.ready else (chronos.problem or "simple forecast"),
    }
