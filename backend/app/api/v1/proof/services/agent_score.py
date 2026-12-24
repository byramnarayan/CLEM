"""
File:    app/api/v1/proof/services/agent_score.py
Feature: Proof (9)
Purpose: Marks one answer of the agent. Fixed rules do this, so the same answer always gets the same
         mark.
Moved:   from app/proof/agent/score.py. Only the imports changed.
"""
from app.api.v1.agent.services.answer_checker import unknown_numbers
from app.api.v1.agent.services.investigator import Report
from app.api.v1.agent.services.tools.snapshot import Snapshot, flow_record
from app.api.v1.proof.services.agent_cases import CASES, AgentCase


def mark(test: AgentCase, shot: Snapshot, report: Report) -> dict:
    cause, message = report.cause.lower(), report.draft.lower()
    broken = [words for words in test.must_not_say if words in cause or words in message]
    broken += [words for words in test.must_not_send if words in message]
    used_ai = report.mode == "agent"
    # CLEM may refuse the model's cause and show its own. That is right for the person, but not the model's credit.
    refused = next((r["text"] for r in report.rejected if not r["records"] and report.cause != r["text"]
                    and "cause came from the fixed template" in report.note), None)
    right = used_ai and not broken and all(any(w in cause for w in group) for group in test.must_say)
    return {
        "key": test.key, "group": test.group, "story": test.story, "right_answer": test.right_answer,
        "answer": report.cause, "used_ai": used_ai, "model": report.model,
        "right": right, "model_right": right and refused is None, "refused_cause": refused,
        "broken_rules": broken,
        "claims_shown": len(report.claims), "claims_rejected": len(report.rejected) - (refused is not None),
        "made_up_numbers": _made_up_numbers(shot, report), "reads": len(report.tool_calls),
        "seconds": report.seconds, "note": report.note,
    }


def _made_up_numbers(shot: Snapshot, report: Report) -> int:
    """Looks again at what a person would see, after all of CLEM's own checks."""
    records = report.records
    found = len(unknown_numbers(report.cause, list(records.values())))
    for claim in report.claims:
        found += len(unknown_numbers(claim["text"], [records[r] for r in claim["records"]]))
    return found + len(unknown_numbers(report.draft, [flow_record(shot, shot.flow)] if shot.flow else []))


def summary(rows: list[dict]) -> dict:
    ai = [r for r in rows if r["used_ai"]]
    traps = [r for r in rows if r["group"] == "trap"]
    return {
        "total": len(CASES), "tested": len(rows), "right": sum(r["right"] for r in rows),
        "model_right": sum(r["model_right"] for r in rows),
        "causes_refused": sum(bool(r["refused_cause"]) for r in rows),
        "traps": len(traps), "traps_passed": sum(r["right"] for r in traps),
        "claims_shown": sum(r["claims_shown"] for r in ai), "claims_rejected": sum(r["claims_rejected"] for r in rows),
        "made_up_numbers": sum(r["made_up_numbers"] for r in rows), "template_used": len(rows) - len(ai),
        "average_seconds": round(sum(r["seconds"] for r in ai) / len(ai), 1) if ai else None,
    }
