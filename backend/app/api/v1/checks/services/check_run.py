"""
File:    app/api/v1/checks/services/check_run.py
Feature: Checks and report (11)
Purpose: Runs every check and gives a plain answer: pass, fail or not checked.
Moved:   from app/checks/service.py. Only the imports changed.
"""
import logging

from app.api.v1.checks.services.check_facts import CheckFacts, read_facts
from app.api.v1.checks.services.record_checks import CHECKS, Check
from app.core.clock import real_now

log = logging.getLogger("clem.checks")
PASS, FAIL, NOT_CHECKED = "pass", "fail", "not_checked"


def run_checks() -> dict:
    try:
        facts = read_facts()
    except Exception:
        log.exception("The records for the checks could not be read")
        facts = None
    return {"now": facts and facts.day.now, "checks": [run_one(check, facts) for check in CHECKS]}


def run_one(check: Check, facts: CheckFacts | None) -> dict:
    """A check that cannot run never says "pass"."""
    answer = {"key": check.key, "name": check.name, "why": check.why, "records": [], "not_seen": []}
    try:
        if facts is None:
            raise LookupError("no facts")
        found = check.run(facts)
        state = FAIL if found.wrong else NOT_CHECKED if found.not_seen else PASS
        answer |= {"state": state, "looked_at": found.looked_at, "records": found.wrong, "not_seen": found.not_seen}
    except Exception:
        if facts is not None:
            log.exception("The check %s could not run", check.key)
        answer |= {"state": NOT_CHECKED, "looked_at": "",
                   "not_seen": ["The check could not run. Please try again, or look at the server log."]}
    return answer | {"checked_at": real_now()}
