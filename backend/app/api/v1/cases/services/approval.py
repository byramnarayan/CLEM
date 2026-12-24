"""
File:    app/api/v1/cases/services/approval.py
Feature: Case handling (5)
Purpose: Propose and approve. The two steps always need two different people.
Moved:   from app/cases/actions/decide.py. Only the imports changed.
"""
from datetime import timedelta
from decimal import Decimal

from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.funding import start_funding
from app.api.v1.cases.services.history import record
from app.api.v1.cases.services.roles import need
from app.api.v1.decision.services.cost_calculator import FUNDING
from app.api.v1.simulator.services.approved import bank_answers_hold
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import money, show_money
from app.models import Case, Proposal, User
from app.worker.day import Day


def propose(day: Day, user: User, case_id: int, card_version: int, option_id: str,
            reason: str) -> Proposal:
    need(user, "propose")
    case = find_open_case(day, case_id)
    card = day.cards.get(case.id)
    if card is None or card.version != card_version:
        raise Conflict("The card has changed. Please read the new card first.", "stale_card")
    if day.pending_proposal(case):
        raise Conflict("A proposal is already waiting for approval.", "already_proposed")
    if day.approved_proposal(case):
        raise Conflict("A decision was already approved for this case.", "already_decided")
    option = next((o for o in card.result["options"] if o["id"] == option_id), None)
    if option is None:
        raise ClemError("This card does not have that option.", "bad_option")
    if not option["available"]:
        raise ClemError(f"This option is not available. {option['why_not']}.", "not_available")
    if option_id != card.option:
        reason = need_reason(reason)

    parts = option.get("parts")
    # The approval limit looks at everything that moves, not at one part.
    amount = sum((money(p["amount"]) for p in parts), Decimal(0)) if parts else card.amount
    proposal = Proposal(case_id=case.id, card_version=card.version, option=option_id, amount=amount, parts=parts,
                        reason=reason.strip()[:400], status="pending", proposed_by_id=user.id,
                        proposed_at=day.now)
    day.session.add(proposal)
    day.proposals.append(proposal)
    record(day.session, case, "proposed", user.name, day.now,
           f"Proposed: {option['label']}." + (f" Reason: {proposal.reason}" if proposal.reason else ""),
           [f"CARD-{case.id}.{card.version}"])
    return proposal


def answer(day: Day, user: User, case_id: int, proposal_id: int, approve: bool, reason: str) -> None:
    need(user, "approve")
    case = find_open_case(day, case_id)
    proposal = day.pending_proposal(case)
    if proposal is None or proposal.id != proposal_id:
        raise Conflict("The advice has changed, so this proposal can no longer be approved.", "stale")
    if proposal.proposed_by_id == user.id:
        raise NotAllowed("You proposed this, so another person must approve it.")
    if not approve:
        reason = need_reason(reason)
    _check_limit(day, user, proposal)

    proposal.decided_by_id, proposal.decided_at = user.id, day.now
    proposal.decision_reason = reason.strip()[:400] or None
    proposal.status = "approved" if approve else "rejected"
    if not approve:
        record(day.session, case, "rejected", user.name, day.now, f"Rejected. Reason: {reason}")
        return
    card = day.cards[case.id]
    label = next(o["label"] for o in card.result["options"] if o["id"] == proposal.option)
    record(day.session, case, "approved", user.name, day.now, f"Approved: {label}.",
           [f"CARD-{case.id}.{proposal.card_version}"])
    if proposal.option in FUNDING:
        start_funding(day, case, proposal)
    elif proposal.option in ("hold", "release"):
        _answer_queue(day, case, proposal)


def _check_limit(day: Day, user: User, proposal: Proposal) -> None:
    limit = day.setting("approval_limit")
    moves_cash = proposal.option in (*FUNDING, "release")
    if user.role == "checker" and moves_cash and proposal.amount > limit:
        raise NotAllowed(f"This is above {show_money(limit)}. The on-call senior must approve it.")


def _answer_queue(day: Day, case: Case, proposal: Proposal) -> None:
    """Tell the release queue the answer. The bank, not CLEM, releases the payment."""
    item = next(i for i in day.instructions if i.id == case.instruction_id)
    item.status = "held" if proposal.option == "hold" else "released"
    planned = day.flows.get(item.expected_id) if item.expected_id else None
    if proposal.option == "hold" and planned:
        bank_answers_hold(day.session, day.now + timedelta(minutes=10),
                          day.reference.accounts[item.account_id].code, planned,
                          day.reference.parties[planned.counterparty_id].name)
