"""
File:    app/api/v1/decision/services/plan_progress.py
Feature: Decision card (4)
Purpose: Where each step of an approved plan is now. The bank's record decides, not CLEM.
Moved:   from app/decision/plan/progress.py. Only the imports changed.
"""
from datetime import datetime

from app.models import ExpectedFlow, Proposal

STATES = {"open": "waiting", "settled": "done", "failed": "failed"}


def part_state(flows: dict[int, ExpectedFlow], part: dict) -> str:
    """planned, waiting, done or failed."""
    if part["kind"] == "delay":
        flow = flows.get(part["flow_id"])
        return "done" if flow and flow.due_at >= datetime.fromisoformat(part["new_time"]) else "planned"
    if "reference" not in part:
        return "planned"
    flow = next((f for f in flows.values() if f.reference == part["reference"]), None)
    return STATES.get(flow.status, "failed") if flow else "failed"


def parts_view(flows: dict[int, ExpectedFlow], proposal: Proposal) -> list[dict] | None:
    return proposal.parts and [{**p, "state": part_state(flows, p)} for p in proposal.parts]
