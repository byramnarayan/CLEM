"""
File:    app/api/v1/proof/services/agent_test.py
Feature: Proof (9)
Purpose: Runs the cases one by one. It stops when the model has no requests left, and can go on
         later.
Moved:   from app/proof/agent/run.py. Only the imports changed.
"""
import time
from collections.abc import Callable

from app.api.v1.agent.services.groq_client import GroqClient
from app.api.v1.agent.services.investigator import investigate
from app.api.v1.proof.services.agent_cases import CASES
from app.api.v1.proof.services.agent_picture import build
from app.api.v1.proof.services.agent_score import mark

PAUSE = 20.0  # seconds between cases, because the model has a limit for each minute
SECOND_TRY = 65.0


def run_cases(client: GroqClient, done: list[dict], save: Callable[[list[dict]], None],
              sleep: Callable[[float], None] = time.sleep) -> bool:
    """Tests every case that is not in `done`. Returns False when the model stopped answering."""
    rows = list(done)
    finished = {r["key"] for r in rows}
    waiting = [c for c in CASES if c.key not in finished]
    for position, test in enumerate(waiting):
        if position:
            sleep(PAUSE)
        shot = build(test)
        report = investigate(shot, client)
        if report.failed == "no_answer":
            sleep(SECOND_TRY)
            shot = build(test)
            report = investigate(shot, client)
        if report.failed == "no_answer":
            return False  # no score for this case: it was not tested
        rows.append(mark(test, shot, report))
        save(rows)
    return True
