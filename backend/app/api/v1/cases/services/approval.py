"""
File:    app/api/v1/cases/services/approval.py
Feature: Case handling (5)
Purpose: Propose and approve. The two steps always need two different people.
Moved:   from app/cases/actions/decide.py. Only the imports changed.
"""
from datetime import timedelta
from decimal import Decimal

from app.api.v1.cases.services.approved_total import MOVES_CASH, approved_so_far
from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.funding import start_funding
from app.api.v1.cases.services.history import record
from app.api.v1.cases.services.roles import need
from app.api.v1.decision.services.advice_rules import CHECK_FUNDING, WAIT
from app.api.v1.decision.services.cost_calculator import FUNDING
from app.api.v1.decision.services.planner.saved_plans import funding_cases
from app.api.v1.simulator.services.approved import bank_answers_hold
from app.core.clock import show_time
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import money, show_money
from app.models import Case, DecisionCard, Proposal, User
from app.worker.day import Day


def propose(day: Day, user: User, case_id: int, card_version: int, option_id: str,
            reason: str) -> Proposal:
    need(user, "propose")
    case = find_open_case(day, case_id)
    card = _same_card(day, case, card_version)
    if card.advice == CHECK_FUNDING:
        raise Conflict("The approved funding already covers this gap, so it cannot be borrowed again. Call the lender.",
                       "not_confirmed")
    payment_id, instruction_id = _about(day, case, card)
    if day.pending_proposal(case):
        raise Conflict("A proposal is already waiting for approval.", "already_proposed")
    if payment_id and any(p.status == "pending" and p.payment_id == payment_id for p in day.proposals):
        raise Conflict("Another case already has an open proposal for this payment.", "already_proposed")
    if any(p.card_version == card.version for p in day.live_decisions(case, payment_id)):
        raise Conflict("A decision was already approved on this card.", "already_decided")
    option = next((o for o in card.result["options"] if o["id"] == option_id), None)
    if option is None:
        raise ClemError("This card does not have that option.", "bad_option")
    if not option["available"]:
        raise ClemError(f"This option is not available. {option['why_not']}.", "not_available")
    planned = day.planner_on and "joint" in card.inputs
    if planned and card.advice == WAIT and option_id in FUNDING:
        raise Conflict(f"This is not due yet. Decide by {show_time(card.decide_by)}.", "not_due")
    if option_id != card.option:
        reason = need_reason(reason)

    parts = option.get("parts")
    # The approval limit looks at everything that moves, not at one part.
    amount = sum((money(p["amount"]) for p in parts), Decimal(0)) if parts else card.amount
    proposal = Proposal(case_id=case.id, card_version=card.version, payment_id=payment_id,
                        instruction_id=instruction_id, option=option_id,
                        plan_id=day.plans[case.account_id].id if planned else None, amount=amount, parts=parts,
                        reason=reason.strip()[:400], status="pending", proposed_by_id=user.id,
                        proposed_at=day.now)
    day.session.add(proposal)
    day.proposals.append(proposal)
    record(day.session, case, "proposed", user.name, day.now,
           f"Proposed: {option['label']}." + (f" Reason: {proposal.reason}" if proposal.reason else ""),
           [f"CARD-{case.id}.{card.version}"])
    return proposal


def _same_card(day: Day, case: Case, card_version: int) -> DecisionCard:
    """People decide on what they saw. The version always comes from the screen, never from here."""
    card = day.cards.get(case.id)
    if card is None or card.version != card_version:
        raise Conflict("The card has changed. Please read the new card first.", "stale_card")
    return card


def _about(day: Day, case: Case, card: DecisionCard) -> tuple[int | None, int | None]:
    """The payment, and the row in the release queue. A payment that is not in the schedule has only the row."""
    if card.inputs["kind"] == "amount":
        item = next(i for i in day.instructions if i.id == case.instruction_id)
        return item.expected_id, item.id
    return card.inputs["payment"]["id"], None


def answer(day: Day, user: User, case_id: int, proposal_id: int, approve: bool, reason: str,
           card_version: int) -> None:
    need(user, "approve")
    case = find_open_case(day, case_id)
    proposal = day.pending_proposal(case)
    if proposal is None or proposal.id != proposal_id:
        raise Conflict("The advice has changed, so this proposal can no longer be approved.", "stale")
    card = _same_card(day, case, card_version)
    if _about(day, case, card) != (proposal.payment_id, proposal.instruction_id):
        raise Conflict("The advice has changed, so this proposal can no longer be approved.", "stale")
    if proposal.proposed_by_id == user.id:
        raise NotAllowed("You proposed this, so another person must approve it.")
    if not approve:
        reason = need_reason(reason)
    _check_limit(day, user, proposal)

    if not approve:
        _decided(proposal, user, day, reason, "rejected")
        record(day.session, case, "rejected", user.name, day.now, f"Rejected. Reason: {reason}")
        return
    earlier = day.live_decisions(case, proposal.payment_id)
    label = next(o["label"] for o in card.result["options"] if o["id"] == proposal.option)
    record(day.session, case, "approved", user.name, day.now, f"Approved: {label}.",
           [f"CARD-{case.id}.{proposal.card_version}"])
    if proposal.plan_id:
        for other in funding_cases(day, case.account_id):
            if other is not case:
                record(day.session, other, "approved", user.name, day.now,
                       f"Decided together with case {case.id}: {label}.", [f"CARD-{case.id}.{proposal.card_version}"])
    if proposal.option in FUNDING:
        start_funding(day, case, proposal)
    elif proposal.option in ("hold", "release"):
        _answer_queue(day, case, proposal)
    _decided(proposal, user, day, reason, "approved")  # the last step, because the database now locks the row
    for old in earlier:
        if old.option == "wait":
            day.add_result(old, "replaced", user.name, f"A newer decision was approved: {label}.")


def _decided(proposal: Proposal, user: User, day: Day, reason: str, status: str) -> None:
    proposal.decided_by_id, proposal.decided_at = user.id, day.now
    proposal.decision_reason = reason.strip()[:400] or None
    proposal.status = status


def _check_limit(day: Day, user: User, proposal: Proposal) -> None:
    """The limit is for everything that one checker approves in a day, so two halves cannot go around it."""
    limit, before = day.setting("approval_limit"), approved_so_far(day, user)
    if user.role == "checker" and proposal.option in MOVES_CASH and before + proposal.amount > limit:
        already = f" You approved {show_money(before)} today." if before else ""
        raise NotAllowed(f"This is above {show_money(limit)}.{already} The on-call senior must approve it.")


def _answer_queue(day: Day, case: Case, proposal: Proposal) -> None:
    """Tell the release queue the answer. The bank, not CLEM, releases the payment."""
    item = next(i for i in day.instructions if i.id == case.instruction_id)
    item.status = "held" if proposal.option == "hold" else "released"
    planned = day.flows.get(item.expected_id) if item.expected_id else None
    if proposal.option == "hold" and planned:
        bank_answers_hold(day.session, day.now + timedelta(minutes=10),
                          day.reference.accounts[item.account_id].code, planned,
                          day.reference.parties[planned.counterparty_id].name)
