"""
File:    app/api/v1/system/routes.py
Feature: System
Purpose: Live updates for the screens and the health check for monitoring.
Moved:   from app/api/routes/overview.py. Only the file changed.
"""
import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.api.deps import CurrentUser
from app.api.v1.estimates.services.chronos_forecast import chronos
from app.core.config import get_settings
from app.core.database import read_together
from app.core.live import live
from app.core.shutdown import stopping

router = APIRouter(tags=["Overview"])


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

