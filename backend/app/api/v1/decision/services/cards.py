"""
File:    app/api/v1/decision/services/cards.py
Feature: Decision card (4)
Purpose: Saves a new card version only when something important has changed.
Moved:   from app/decision/cards.py. Only the imports changed.
"""
from datetime import datetime

from app.api.v1.cases.services.history import SYSTEM, record
from app.api.v1.decision.services.advice_rules import decide
from app.models import Case, DecisionCard
from app.worker.day import Day

# A change here means people must look again.
KEY_FIELDS = ("advice", "option", "amount", "decide_by")
SHOWN_FIELDS = (*KEY_FIELDS, "headline", "chance", "break_even", "notes", "causes", "confidence",
                "options")


def plan_parts(result: dict) -> list[dict] | None:
    """The steps of the combined plan on this card, if it has one."""
    return next((o["parts"] for o in result["options"] if o["id"] == "plan"), None)


def _same(field: str, first: dict, second: dict) -> bool:
    """The deadline is saved as text. The same moment can be written with two offsets, so compare moments."""
    a, b = first[field], second[field]
    if field == "decide_by" and a and b:
        return datetime.fromisoformat(a) == datetime.fromisoformat(b)
    return a == b


def same_advice(first: dict, second: dict) -> bool:
    """A plan can keep its total while its parts change. The checker must then see the new plan."""
    return (all(_same(field, first, second) for field in KEY_FIELDS) and plan_parts(first) == plan_parts(second)
            and _may_wait(first) == _may_wait(second))


def _may_wait(result: dict) -> bool:
    """Can people still accept the risk? An unchecked debit takes that option away."""
    return next((o["available"] for o in result["options"] if o["id"] == "wait"), True)


def _stop_old_decisions(day: Day, case: Case, card: DecisionCard, now: datetime) -> None:
    """People must never approve advice that has changed since it was proposed."""
    waiting = day.pending_proposal(case)
    if waiting:
        waiting.status = "stale"
        record(day.session, case, "stale", SYSTEM, now,
               f"The advice changed, so the proposal on card {waiting.card_version} can no longer be "
               "approved. Please look at the new card.", [f"CARD-{case.id}.{card.version}"])
    accepted = day.approved_proposal(case)
    if accepted and accepted.option == "wait" and (
            card.advice == "act" or card.amount > accepted.amount or not _may_wait(card.result)):
        accepted.status = "stale"
        record(day.session, case, "stale", SYSTEM, now,
               "The risk that was accepted has changed. Please decide again.",
               [f"CARD-{case.id}.{card.version}"])


def update_card(day: Day, case: Case, inputs: dict, now: datetime) -> dict:
    result = decide(inputs)
    last = day.cards.get(case.id)
    payment = inputs.get("payment")
    if payment and result["shortfall"] > 0:
        case.payment_id = payment["id"]
    if last and all(_same(field, last.result, result) for field in SHOWN_FIELDS):
        return result
    card = DecisionCard(
        case_id=case.id, version=last.version + 1 if last else 1, made_at=now,
        advice=result["advice"], headline=result["headline"], option=result["option"],
        amount=result["amount"], probability=result["chance"],
        decide_by=result["decide_by"] and datetime.fromisoformat(result["decide_by"]),
        inputs=inputs, result=result,
    )
    day.session.add(card)
    day.cards[case.id] = card
    if last is None or not same_advice(last.result, result):
        _stop_old_decisions(day, case, card, now)
        record(day.session, case, "advice", SYSTEM, now, f"Card {card.version}: {result['headline'].rstrip('.')}.",
               [f"CARD-{case.id}.{card.version}"])
    return result
