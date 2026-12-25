"""
File:    app/api/v1/decision/services/cards.py
Feature: Decision card (4)
Purpose: Saves a new card version only when something important has changed.
Moved:   from app/decision/cards.py. Only the imports changed.
"""
from datetime import datetime

from app.api.v1.cases.services.history import SYSTEM, record
from app.api.v1.decision.services.advice_rules import decide
from app.core.money import money
from app.models import Case, CasePayment, DecisionCard
from app.worker.day import Day

# A change here means people must look again.
KEY_FIELDS = ("advice", "option", "amount", "decide_by")
SHOWN_FIELDS = (*KEY_FIELDS, "headline", "chance", "break_even", "notes", "causes", "confidence",
                "options", "committed_funding", "not_confirmed")


def plan_parts(result: dict) -> list[dict] | None:
    """The steps of the combined plan on this card, if it has one."""
    return next((o["parts"] for o in result["options"] if o["id"] == "plan"), None)


def _same(field: str, first: dict, second: dict) -> bool:
    """The deadline is saved as text. The same moment can be written with two offsets, so compare moments."""
    a, b = first.get(field), second.get(field)
    if field in ("committed_funding", "not_confirmed"):  # older cards do not have these
        return (a or 0) == (b or 0)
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


def _what_changed(last: DecisionCard, card: DecisionCard) -> str:
    """The reason in plain words, for the owner of the case."""
    if _may_wait(last.result) and not _may_wait(card.result):
        why = next(o["why_not"] for o in card.result["options"] if o["id"] == "wait")
        return why if "statement_failed" in card.inputs else f"{why}, because it is not in the balance"
    return f'The advice was "{last.headline.rstrip(".")}" and is now "{card.headline.rstrip(".")}"'


def _stop_old_decisions(day: Day, case: Case, last: DecisionCard, card: DecisionCard, now: datetime) -> None:
    """People must never approve advice that has changed since it was proposed."""
    owner, why = day.reference.users[case.owner_id].name, _what_changed(last, card)
    waiting = day.pending_proposal(case)
    if waiting:
        waiting.status = "stale"
        record(day.session, case, "stale", SYSTEM, now,
               f"{owner}: the advice changed, so the proposal on card {waiting.card_version} can no longer be "
               f"approved. {why}. Please look at the new card.", [f"CARD-{case.id}.{card.version}"])
    payment = card.inputs.get("payment")
    accepted = day.approved_proposal(case, payment["id"]) if payment else None
    if accepted and accepted.option == "wait" and (
            card.advice == "act" or card.amount > accepted.amount or not _may_wait(card.result)):
        day.add_result(accepted, "out_of_date", SYSTEM, why)
        record(day.session, case, "stale", SYSTEM, now,
               f"{owner}: the accepted risk is out of date. {why}. Please decide again.",
               [f"CARD-{case.id}.{card.version}"])


def _payment_id(inputs: dict) -> int | None:
    return (inputs.get("payment") or {}).get("id")


def _link_payment(day: Day, case: Case, payment_id: int, result: dict, version: int, now: datetime) -> None:
    """The case now has to follow this payment until the bank confirms its result."""
    link = next((p for p in day.payments_of(case) if p.payment_id == payment_id), None)
    if link is None:
        link = CasePayment(case_id=case.id, payment_id=payment_id, card_version=version, linked_at=now, note="")
        day.session.add(link)
        day.case_payments.append(link)
    link.shortfall = money(result["shortfall"])
    link.cost_of_failing = None if result["cost_of_failing"] is None else money(result["cost_of_failing"])
    link.result = link.finished_at = None  # a payment that was safe can be at risk again


def update_card(day: Day, case: Case, inputs: dict, now: datetime) -> dict:
    result = decide(inputs)
    last = day.cards.get(case.id)
    payment = inputs.get("payment")
    other = last is not None and _payment_id(last.inputs) != _payment_id(inputs)
    same = last is not None and not other and all(_same(field, last.result, result) for field in SHOWN_FIELDS)
    version = 1 if last is None else last.version if same else last.version + 1
    if payment and result["shortfall"] > 0:
        case.payment_id = payment["id"]
        _link_payment(day, case, payment["id"], result, version, now)
    if same:
        return result
    card = DecisionCard(
        case_id=case.id, version=version, made_at=now,
        advice=result["advice"], headline=result["headline"], option=result["option"],
        amount=result["amount"], probability=result["chance"],
        decide_by=result["decide_by"] and datetime.fromisoformat(result["decide_by"]),
        inputs=inputs, result=result,
    )
    day.session.add(card)
    day.cards[case.id] = card
    if last is None or other and result["shortfall"] > 0 or not same_advice(last.result, result):
        if last:
            _stop_old_decisions(day, case, last, card, now)
        record(day.session, case, "advice", SYSTEM, now, f"Card {card.version}: {result['headline'].rstrip('.')}.",
               [f"CARD-{case.id}.{card.version}"])
    return result
