"""
File:    app/api/v1/decision/services/what_if.py
Feature: Decision card (4)
Purpose: Answers "what if?" by running the same rules on a changed copy of the facts.
Moved:   from app/decision/what_if.py. Only the imports changed.
"""
from copy import deepcopy

from app.api.v1.decision.services.advice_rules import decide


def what_if(inputs: dict, chance_not_arriving: float | None, cost_of_failing: float | None,
            borrowing_rate: float | None) -> dict:
    changed = deepcopy(inputs)
    if chance_not_arriving is not None:
        for receipt in changed["receipts"]:
            if receipt["late"]:
                receipt["chance"] = receipt["low"] = receipt["high"] = 1 - chance_not_arriving
    if cost_of_failing is not None:
        changed["payment"]["hard_deadline"] = False
        changed["payment"]["late_charge"] = cost_of_failing
    if borrowing_rate is not None:
        changed["settings"]["overnight_rate"] = borrowing_rate
    result = decide(changed)
    return {key: result[key] for key in ("advice", "headline", "chance", "break_even", "options",
                                         "cost_of_failing", "shortfall", "confidence")}
