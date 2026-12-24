"""
File:    app/api/v1/cases/services/outcomes.py
Feature: Case handling (5)
Purpose: Saves what really happened beside what CLEM predicted, once the bank confirms it.
Moved:   from app/cases/outcomes.py. Only the imports changed.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select

from app.api.v1.cases.services.history import SYSTEM, move_case, record
from app.api.v1.cases.services.lifecycle import ACCEPTING
from app.api.v1.decision.services.plan_progress import part_state
from app.core.money import money, show_money
from app.models import (
    AppState,
    Case,
    ExpectedFlow,
    Feedback,
    FeedbackResult,
    Outcome,
    Proposal,
)
from app.worker.day import Day


def settle_cases(day: Day, now: datetime) -> None:
    for case in day.open_cases():
        if case.type == "wrong_amount" and not case.confirming_event_id:
            _payment_released(day, case, now)
        if case.confirming_event_id or case.type not in ("late_receipt", "unusual_cash"):
            continue
        payment = day.flows.get(case.payment_id) if case.payment_id else None
        receipt = day.flows.get(case.expected_id) if case.expected_id else None
        if payment and payment.status == "settled":
            _finish(day, case, now, payment, short=False)
        elif payment and payment.status == "failed":
            _finish(day, case, now, payment, short=True)
        elif receipt and receipt.status == "settled":
            _receipt_landed(day, case, receipt, now)


def _payment_released(day: Day, case: Case, now: datetime) -> None:
    item = next((i for i in day.instructions if i.id == case.instruction_id), None)
    if item is None or item.status != "released":
        return
    booked = next((m for m in day.movements if m.direction == "out"
                   and m.reference == item.reference and m.account_id == item.account_id), None)
    if booked:
        case.confirming_event_id = booked.event_id
        save_outcome(day, case, now, None, Decimal(0), "The bank released the payment after two approvals.")
        _to_accept(day, case, now, f"The bank record shows {item.reference} was paid.",
                   [f"MV-{booked.id}", f"EV-{booked.event_id}"])


def _event_for(day: Day, flow: ExpectedFlow) -> int | None:
    """The bank record that proves what happened to this flow."""
    if flow.status == "failed":
        return next((e.id for e in reversed(day.failures) if e.payload["reference"] == flow.reference), None)
    movement_id = next((m.movement_id for m in reversed(day.matches) if m.expected_id == flow.id), None)
    return next((m.event_id for m in day.movements if m.id == movement_id), None)


def _to_accept(day: Day, case: Case, now: datetime, text: str, evidence: list[str]) -> None:
    if case.step == ACCEPTING:
        record(day.session, case, "confirmed", SYSTEM, now, text, evidence)
    else:
        move_case(day.session, case, ACCEPTING, SYSTEM, now, text, evidence)


def _drop_open_proposal(day: Day, case: Case) -> None:
    waiting = day.pending_proposal(case)
    if waiting:
        waiting.status = "stale"


def _receipt_landed(day: Day, case: Case, receipt: ExpectedFlow, now: datetime) -> None:
    """The money came by itself. If funding was already approved, its cost is real."""
    if day.open_funding(case):
        return  # wait for the bank to confirm the funding, then record both
    event_id = _event_for(day, receipt)
    case.confirming_event_id = event_id
    _drop_open_proposal(day, case)
    cost, note = _cost(day, case, short=False)
    if cost:
        note = f"The money arrived after we funded the gap. The funding was not needed. {note}"
    save_outcome(day, case, now, False, cost, note or "The money arrived. No funding was needed.")
    _to_accept(day, case, now, f"{receipt.reference} arrived in full. No more action is needed.",
               [f"EV-{event_id}", f"FL-{receipt.id}"])


def _finish(day: Day, case: Case, now: datetime, payment: ExpectedFlow, short: bool) -> None:
    event_id = _event_for(day, payment)
    case.confirming_event_id = event_id
    _drop_open_proposal(day, case)
    approved = day.approved_proposal(case)
    funded = bool(day.funding_for(case)) or bool(approved and approved.option == "plan")
    cost, note = _cost(day, case, short)
    happened = short or funded and not _receipt_in_time(day, case, payment)
    text = (f"{payment.reference} did not settle by its deadline." if short
            else f"{payment.reference} settled.")
    save_outcome(day, case, now, happened, cost, f"{text} {note}".strip())
    evidence = [f"FL-{payment.id}"] + ([f"EV-{event_id}"] if event_id else [])
    _to_accept(day, case, now, text, evidence)


def _receipt_in_time(day: Day, case: Case, payment: ExpectedFlow) -> bool:
    receipt = day.flows.get(case.expected_id) if case.expected_id else None
    return bool(receipt and receipt.settled_at and receipt.settled_at <= payment.due_at)


def _cost(day: Day, case: Case, short: bool) -> tuple[Decimal, str]:
    card = day.cards.get(case.id)
    approved = day.approved_proposal(case)
    total, notes = funding_cost(day, case, approved), []
    if total:
        notes.append(f"Funding cost {show_money(total)}.")
    if short and card and card.result["cost_of_failing"]:
        total += money(card.result["cost_of_failing"])
        notes.append(f"Missing the deadline cost {show_money(card.result['cost_of_failing'])}.")
    return total, " ".join(notes)


def funding_cost(day: Day, case: Case, approved: Proposal | None) -> Decimal:
    """The approved fix, and the finished steps of an earlier plan that failed half way."""
    total = Decimal(0)
    if approved and approved.option == "plan":
        total += sum((money(p["cost"]) for p in approved.parts), Decimal(0))
    elif approved and approved.option == "own_cash":
        total += money(day.setting("transfer_fee"))
    elif approved and approved.option == "borrow":
        total += money(approved.amount * day.setting("overnight_rate") / 100 / 360)
    return total + sum((finished_cost(day, p) for p in day.failed_proposals(case)), Decimal(0))


def finished_cost(day: Day, failed: Proposal) -> Decimal:
    """What the finished steps of a plan cost, when another step of it failed."""
    return sum((money(p["cost"]) for p in failed.parts or [] if part_state(day.flows, p) == "done"), Decimal(0))


def save_outcome(day: Day, case: Case, now: datetime, happened: bool | None, cost: Decimal, note: str) -> None:
    if case.id in day.with_outcome:
        return
    day.with_outcome.add(case.id)
    decided = day.approved_proposal(case)
    card = day.cards.get(case.id)
    day.session.add(Outcome(case_id=case.id, predicted=card.probability if card else None,
                            shortfall_happened=happened, actual_cost=cost, note=note,
                            recorded_at=now))
    if happened is not None:
        _check_feedback(day, case, happened or bool(decided and decided.option != "wait"))


def _check_feedback(day: Day, case: Case, mattered: bool) -> None:
    """People can be wrong too. Compare what they said with what happened."""
    clock = day.session.get(AppState, "clock").value  # reviews from an earlier demo day do not count
    rows = select(Feedback).where(Feedback.case_key == case.key, Feedback.kind == "critical",
                                  Feedback.source == "person",
                                  Feedback.at >= datetime.fromisoformat(clock["started"]))
    for item in day.session.scalars(rows):
        said_critical = item.new_value == "critical"
        if said_critical == mattered:
            note = "The result agrees with this feedback."
        elif mattered:
            note = "This case did matter, so the feedback is not used for training."
        else:
            continue  # called critical, and it ended well. That does not make it wrong.
        day.session.add(FeedbackResult(feedback_id=item.id, supported=said_critical == mattered,
                                       note=note))
