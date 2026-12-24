"""
File:    app/api/v1/agent/services/reason_checker.py
Feature: AI agent (6)
Purpose: Stops the agent from guessing. A reason is shown only when some record could support one.
Moved:   from app/agent/checks/reason.py. Only the imports changed.
"""
from app.api.v1.agent.services.tools.readonly_tools import TOOLS
from app.api.v1.agent.services.tools.snapshot import Snapshot

SAYS_UNKNOWN = ("not known", "unknown", "no reason", "not clear", "unclear", "not given", "no explanation",
                "not explained", "cannot be determined", "not stated")
GUESSED = "It guesses a reason. No bank message, silent feed or shared clearing agent supports one."


def can_have_a_reason(shot: Snapshot) -> bool:
    """For a late receipt, only these three things can explain why the money is missing."""
    if shot.case.type != "late_receipt" or shot.flow is None:
        return True  # for other cases, the difference itself is the finding
    if TOOLS["get_bank_messages"].run(shot) or not shot.day.feed_ok(shot.case.account_id):
        return True
    return len(late_with_same_agent(shot)) > 1


def late_with_same_agent(shot: Snapshot) -> list[dict]:
    """Every late receipt that uses the same clearing agent as this one, with this one included."""
    if shot.flow is None or shot.flow.direction != "in":
        return []
    agent = shot.day.reference.parties[shot.flow.counterparty_id].clearing_agent
    return [r for r in TOOLS["get_receipts_today"].run(shot)
            if r["clearing_agent"] == agent and r["status"] == "open" and r["minutes_past_due"] > 0]


def is_a_guess(cause: str, shot: Snapshot) -> bool:
    return not can_have_a_reason(shot) and not any(words in cause.lower() for words in SAYS_UNKNOWN)
