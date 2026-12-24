"""
File:    app/api/v1/agent/services/proof_records.py
Feature: AI agent (6)
Purpose: Keeps the proof behind an explanation, so a person can open every record later.
Moved:   from app/agent/proof.py. Only the imports changed.
"""
from app.api.v1.agent.services.tools.readonly_tools import TOOLS
from app.api.v1.agent.services.tools.snapshot import Snapshot

# What checks/claims.py and the investigator test before anything is shown.
CHECKS = (
    "Every claim names at least one record",
    "The agent really read each of those records",
    "Every number in a claim is in its records",
    "A reason for late money is shown only when a message, a silent feed or a shared clearing agent supports it",
    "The message to the bank has no other numbers of ours",
)


def proof_records(shot: Snapshot, seen: dict[str, dict], claims: list[dict]) -> dict[str, dict]:
    """Every record the agent read, and any record that the fixed template used."""
    needed = {record_id for claim in claims for record_id in claim["records"]} - seen.keys()
    found = dict(seen)
    if needed:
        for tool in TOOLS.values():
            found |= {r["id"]: r for r in tool.run(shot) if r["id"] in needed}
    return found
