"""Propose and approve. The two steps always need two different people."""
from datetime import timedelta
from decimal import Decimal

from app.cases.actions.common import find_open_case, need_reason
from app.cases.history import record
from app.cases.roles import need
from app.core.clock import minutes
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.money import show_money
from app.models import Case, ExpectedFlow, Proposal, User
from app.simulator.approved import bank_answers_funding, bank_answers_hold
from app.worker.day import Day, funding_reference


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

    proposal = Proposal(case_id=case.id, card_version=card.version, option=option_id, amount=card.amount,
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
    if proposal.option in ("borrow", "own_cash"):
        _expect_funding(day, case, proposal)
    elif proposal.option in ("hold", "release"):
        _answer_queue(day, case, proposal)


def _check_limit(day: Day, user: User, proposal: Proposal) -> None:
    limit = day.setting("approval_limit")
    moves_cash = proposal.option in ("borrow", "own_cash", "release")
    if user.role == "checker" and moves_cash and proposal.amount > limit:
        raise NotAllowed(f"This is above {show_money(limit)}. The on-call senior must approve it.")


def _expect_funding(day: Day, case: Case, proposal: Proposal) -> None:
    """CLEM does not move money. It writes down the funding it now expects to see."""
    prefix = funding_reference(case.id, "")
    earlier = sum(f.reference.startswith(prefix) and f.direction == "in" for f in day.flows.values())
    reference = funding_reference(case.id, earlier + 1)
    due = day.now + minutes(day.setting("funding_minutes"))
    account = day.reference.accounts[case.account_id]
    source = None
    if proposal.option == "own_cash":
        source = day.reference.accounts[day.cards[case.id].inputs["spare_cash"]["account_id"]]
    party = day.reference.party_by_name["Our bank"]

    def flow(account_id: int, direction: str, name: str) -> None:
        day.add([ExpectedFlow(
            id=day.ids.next(ExpectedFlow), reference=name, account_id=account_id, counterparty_id=party.id,
            direction=direction, kind="funding", amount=proposal.amount, due_at=due, hard_deadline=False,
            late_charge=Decimal(0) if direction == "out" else None, settled_amount=Decimal(0),
            status="open")])

    flow(account.id, "in", reference)
    if source:
        flow(source.id, "out", f"{reference}-OUT")
    bank_answers_funding(day.session, due - timedelta(minutes=2), account.code,
                         source.code if source else None, proposal.amount, reference)


def _answer_queue(day: Day, case: Case, proposal: Proposal) -> None:
    """Tell the release queue the answer. The bank, not CLEM, releases the payment."""
    item = next(i for i in day.instructions if i.id == case.instruction_id)
    item.status = "held" if proposal.option == "hold" else "released"
    planned = day.flows.get(item.expected_id) if item.expected_id else None
    if proposal.option == "hold" and planned:
        bank_answers_hold(day.session, day.now + timedelta(minutes=10),
                          day.reference.accounts[item.account_id].code, planned,
                          day.reference.parties[planned.counterparty_id].name)
