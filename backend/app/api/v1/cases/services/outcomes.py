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
from app.api.v1.decision.services.advice_rules import decide
from app.api.v1.decision.services.cost_calculator import FUNDING
from app.api.v1.decision.services.inputs import payment_gap as gap_inputs
from app.api.v1.decision.services.plan_progress import part_state
from app.core.money import money, show_money
from app.models import (
    AppState,
    Case,
    CasePayment,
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
        if day.open_funding(case):
            continue  # first the bank confirms the funding, then its cost and the result are saved together
        links = day.payments_of(case)
        finished = [link for link in links if link.result is None and _payment_result(day, case, link, now)]
        left = [link for link in links if link.result is None]
        receipt = day.flows.get(case.expected_id) if case.expected_id else None
        landed = receipt is not None and receipt.status == "settled"
        if links and not left:
            _finish(day, case, now, finished or links)
        elif landed and not any(payment_gap(day, day.flows[link.payment_id], now) > 0 for link in left):
            _receipt_landed(day, case, receipt, left, now)
        else:  # another payment of this case is still at risk, so the case stays open
            for link in finished:
                payment = day.flows[link.payment_id]
                record(day.session, case, "confirmed", SYSTEM, now, _what_happened(payment, link),
                       _evidence(payment, link))


def payment_gap(day: Day, payment: ExpectedFlow, now: datetime) -> float:
    return decide(gap_inputs(day, payment, now))["shortfall"]


def _payment_result(day: Day, case: Case, link: CasePayment, now: datetime) -> bool:
    """The bank record of the payment is its result. Returns False while there is none."""
    payment = day.flows.get(link.payment_id)
    if payment is None or payment.status not in ("settled", "failed"):
        return False
    short = payment.status == "failed"
    # One decision covers every case about this payment, so the funding may be on another case.
    funded = any(p.option in FUNDING for c in day.cases.values() for p in _decisions(day, c, link.payment_id))
    link.result, link.finished_at, link.event_id = payment.status, now, _event_for(day, payment)
    link.shortfall_happened = short or funded and not _receipt_in_time(day, case, payment)
    link.cost, link.note = _cost(day, case, link, short)
    return True


def _decisions(day: Day, case: Case, payment_id: int) -> list[Proposal]:
    return day.live_decisions(case, payment_id) + day.failed_proposals(case, payment_id)


def _what_happened(payment: ExpectedFlow, link: CasePayment) -> str:
    return (f"{payment.reference} did not settle by its deadline." if link.result == "failed"
            else f"{payment.reference} settled.")


def _evidence(payment: ExpectedFlow, link: CasePayment) -> list[str]:
    return [f"FL-{payment.id}"] + ([f"EV-{link.event_id}"] if link.event_id else [])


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


def _receipt_landed(day: Day, case: Case, receipt: ExpectedFlow, left: list[CasePayment], now: datetime) -> None:
    """The money came by itself, and no payment is short now. If funding was already approved, its cost is real."""
    event_id = _event_for(day, receipt)
    case.confirming_event_id = event_id
    _drop_open_proposal(day, case)
    for link in left:
        link.result, link.finished_at, link.shortfall_happened = "safe", now, False
        link.cost, link.note = _cost(day, case, link, short=False)
        if link.cost:
            link.note = f"The money arrived after we funded the gap. The funding was not needed. {link.note}"
    links = day.payments_of(case)
    notes = " ".join(link.note for link in links if link.note)
    save_outcome(day, case, now, any(link.shortfall_happened for link in links), _total(links),
                 notes or "The money arrived. No funding was needed.")
    _to_accept(day, case, now, f"{receipt.reference} arrived in full. No more action is needed.",
               [f"EV-{event_id}", f"FL-{receipt.id}"])


def _total(links: list[CasePayment]) -> Decimal:
    return sum((link.cost or Decimal(0) for link in links), Decimal(0))


def _finish(day: Day, case: Case, now: datetime, finished: list[CasePayment]) -> None:
    """The bank confirmed the result of every payment in this case."""
    case.confirming_event_id = finished[-1].event_id
    _drop_open_proposal(day, case)
    links = day.payments_of(case)
    paid = [(day.flows[link.payment_id], link) for link in links if link.payment_id in day.flows]
    save_outcome(day, case, now, any(link.shortfall_happened for link in links), _total(links),
                 " ".join(f"{_what_happened(p, link)} {link.note}".strip() for p, link in paid))
    new = [(p, link) for p, link in paid if link in finished]
    _to_accept(day, case, now, " ".join(_what_happened(p, link) for p, link in new),
               [name for p, link in new for name in _evidence(p, link)])


def _receipt_in_time(day: Day, case: Case, payment: ExpectedFlow) -> bool:
    receipt = day.flows.get(case.expected_id) if case.expected_id else None
    return bool(receipt and receipt.settled_at and receipt.settled_at <= payment.due_at)


def _cost(day: Day, case: Case, link: CasePayment, short: bool) -> tuple[Decimal, str]:
    total, notes = funding_cost(day, case, link.payment_id), []
    if total:
        notes.append(f"Funding cost {show_money(total)}.")
    if short and link.cost_of_failing:
        total += link.cost_of_failing
        notes.append(f"Missing the deadline cost {show_money(link.cost_of_failing)}.")
    return total, " ".join(notes)


def funding_cost(day: Day, case: Case, payment_id: int) -> Decimal:
    """Every approved fix for this payment, and the money of a failed one that came after all."""
    live = sum((_price(day, p) for p in day.live_decisions(case, payment_id)), Decimal(0))
    return live + sum((finished_cost(day, p) for p in day.failed_proposals(case, payment_id)), Decimal(0))


def _price(day: Day, approved: Proposal) -> Decimal:
    if approved.option == "plan":
        return sum((money(p["cost"]) for p in approved.parts), Decimal(0))
    if approved.option == "own_cash":
        return money(day.setting("transfer_fee"))
    if approved.option == "borrow":
        return money(approved.amount * day.setting("overnight_rate") / 100 / 360)
    return Decimal(0)


def finished_cost(day: Day, failed: Proposal) -> Decimal:
    """What the finished steps of a plan cost, when another step of it failed. Also a loan that came too late."""
    if failed.parts is None:
        flow = next((f for f in day.flows.values() if f.reference == failed.funding_reference), None)
        return _price(day, failed) if flow and flow.status == "settled" else Decimal(0)
    return sum((money(p["cost"]) for p in failed.parts or [] if part_state(day.flows, p) == "done"), Decimal(0))


def save_outcome(day: Day, case: Case, now: datetime, happened: bool | None, cost: Decimal, note: str) -> None:
    decided = day.approved_proposal(case)
    card = day.cards.get(case.id)
    if case.id in day.with_outcome:  # the case was opened again for another payment, so its total is new
        saved = day.session.scalar(select(Outcome).where(Outcome.case_id == case.id))
        saved.shortfall_happened, saved.actual_cost, saved.note, saved.recorded_at = happened, cost, note, now
        return
    day.with_outcome.add(case.id)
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
