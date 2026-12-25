"""
File:    app/api/v1/simulator/routes.py
Feature: Demo bank (12)
Purpose: The demo control panel: the clock, and what the simulated bank does.
Moved:   from app/api/routes/demo.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.agent.services.agent_jobs import agent_jobs
from app.api.v1.simulator.schemas import Jump, Run
from app.api.v1.simulator.service import DEMO_ONLY, SCENARIOS, play
from app.core.clock import at_local, zone
from app.core.config import get_settings
from app.core.database import read_together
from app.core.errors import ClemError
from app.models import AppState
from app.setup import need_demo_mode, new_demo_day
from app.worker.engine import change_bank_plan, changing, move_clock, read_clock, save_clock
from app.worker.scheduler import scheduler

router = APIRouter(prefix="/demo", tags=["Demo"])
SHORTCUTS = ("13:15", "13:30", "14:00", "14:30", "15:00", "16:00", "17:00")


@router.get("")
def state(user: CurrentUser) -> dict:
    clock, broken = read_together(read_clock, lambda s: s.get(AppState, "broken_feeds").value["codes"])
    return {**clock, "broken_feeds": broken, "shortcuts": SHORTCUTS,
            "can_reset": get_settings().demo_mode,
            "buttons": [{"name": n, "label": s[0], "help": s[1]} for n, s in SCENARIOS.items()
                        if n not in DEMO_ONLY or get_settings().demo_mode]}


@router.post("/jump")
def jump(body: Jump, user: CurrentUser) -> dict:
    if body.to:
        now = read_together(read_clock)[0]["now"]
        move_clock(at_local(now.astimezone(zone()).date(), body.to))
    elif body.minutes:
        move_clock(minutes_more=body.minutes)
    else:
        raise ClemError("Please give a time or a number of minutes.")
    agent_jobs.look_for_work()
    return {"ok": True}


@router.post("/play/{name}")
def press(name: str, user: CurrentUser) -> dict:
    if name in DEMO_ONLY:
        need_demo_mode()
    change_bank_plan(lambda session, now: play(session, name, now))
    agent_jobs.look_for_work()
    return {"ok": True}


@router.post("/run")
def run(body: Run, user: CurrentUser) -> dict:
    """Let the clock run: one real minute becomes `speed` business minutes."""
    with changing() as session:
        save_clock(session, running=body.running, speed=body.speed)
    scheduler.set_running(body.running, body.speed)
    return {"ok": True}


@router.post("/reset")
def reset(user: CurrentUser) -> dict:
    need_demo_mode()  # first of all, so a refused reset does not even stop the clock
    scheduler.set_running(False)
    new_demo_day()
    return {"ok": True}
