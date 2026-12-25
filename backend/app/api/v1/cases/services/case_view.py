"""
File:    app/api/v1/cases/services/case_view.py
Feature: Case handling (5)
Purpose: Builds what the case screens show.
Moved:   from app/api/views/cases.py. Only the imports changed.
"""
from datetime import date

from sqlalchemy import select

from app.api.v1.agent.services.agent_jobs import agent_jobs
from app.api.v1.agent.services.proof_records import CHECKS
from app.api.v1.agent.services.replies import CATEGORIES
from app.api.v1.cases.services.approved_total import approved_so_far
from app.api.v1.cases.services.case_rows import case_row, person
from app.api.v1.cases.services.common import find_case
from app.api.v1.cases.services.feedback import MARK_REASONS
from app.api.v1.cases.services.lifecycle import ACCEPTING, OWNER_ROLE
from app.api.v1.cases.services.opening_question import QUESTIONS, question_for
from app.api.v1.cases.services.review import DISMISS_REASONS, MONEY_CASES
from app.api.v1.cases.services.roles import may
from app.api.v1.decision.services.explain import card_explained
from app.api.v1.decision.services.plan_progress import parts_view
from app.api.v1.decision.services.planner.saved_plans import funding_cases
from app.api.v1.estimates.learning.services.features import LABELS
from app.api.v1.estimates.learning.services.similar_cases import similar_correction
from app.api.v1.estimates.learning.services.small_model import why
from app.api.v1.facts.services.openings import opening_question
from app.core.database import read_together
from app.models import (
    BankMessage,
    Case,
    CaseEvent,
    DecisionCard,
    ExpectedFlow,
    Investigation,
    Match,
    Outcome,
    Proposal,
    User,
)
from app.worker.day import Day, funding_references
from app.worker.earlier import limits, today_of
from app.worker.engine import active_model, read_clock

FINISHED_LAST = {"closed": 1}


def list_cases(day: Day, on: date | None = None) -> list[dict]:
    """In a live system: the cases that were open on this day, or were closed on it."""
    start, end = limits(on or today_of(day.now))
    rows = [case_row(day.reference, c, day.cards.get(c.id)) for c in day.cases.values()
            if not day.live or c.opened_at < end and (c.closed_at is None or c.closed_at >= start)]
    far = day.now.replace(year=9000)
    # Critical first, then the most important, then the clock that ends first.
    rows.sort(key=lambda r: (r["step"] == "closed", not r["critical"], -r["priority"], r["clock_ends_at"] or far,
                             r["id"]))
    return rows


def case_detail(case_id: int, user: User, for_report: bool = False) -> dict:
    now = read_together(read_clock)[0]["now"]
    day = Day(None, now, (case_id,))
    case = find_case(day, case_id)
    flow = day.flows.get(case.expected_id) if case.expected_id else None
    party_id = flow.counterparty_id if flow else None

    def rows(table, *where):
        return lambda session: list(session.scalars(select(table).where(*where).order_by(table.id)))

    cards, proposals, events, investigations, outcomes, messages, matches, similar, model = read_together(
        rows(DecisionCard, DecisionCard.case_id == case_id),
        rows(Proposal, Proposal.case_id == case_id),
        rows(CaseEvent, CaseEvent.case_id == case_id),
        rows(Investigation, Investigation.case_id == case_id),
        rows(Outcome, Outcome.case_id == case_id),
        rows(BankMessage, BankMessage.counterparty_id == party_id) if party_id else lambda s: [],
        rows(Match, Match.expected_id == flow.id) if flow else lambda s: [],
        lambda session: similar_correction(session, case, party_id),
        active_model,
    )
    users = day.reference.users
    card = cards[-1] if cards else None
    return {
        **case_row(day.reference, case, card),
        "now": now,
        "card": card and card_view(card),
        "account_id": case.account_id,
        "figures": {name: float(v) for name, v in day.figures(case.account_id).items()} if case.account_id else None,
        "plan_version": _plan_version(day, case, card),
        "linked_cases": [{"id": c.id, "title": c.title} for c in funding_cases(day, case.account_id) if c is not case]
        if case in funding_cases(day, case.account_id) else [],
        "approved_today": {"total": float(approved_so_far(day, user)), "limit": float(day.setting("approval_limit"))}
        if user.role == "checker" else None,
        "decided_card": _decided_card(cards, proposals) if for_report else None,
        "versions": [{"version": c.version, "made_at": c.made_at, "headline": c.headline, "advice": c.advice,
                      "chance": c.result["chance"], "shortfall": c.result["shortfall"]} for c in cards],
        "expected": flow and {
            "id": flow.id, "reference": flow.reference, "party": day.reference.parties[party_id].name,
            "clearing_agent": day.reference.parties[party_id].clearing_agent,
            "amount": float(flow.amount), "settled": float(flow.settled_amount), "due_at": flow.due_at,
            "tolerance": day.reference.parties[party_id].tolerance_minutes, "status": flow.status},
        "past_delays": day.reference.delays.get(party_id, []) if party_id else [],
        "past_delays_from": day.reference.delays_from(party_id) if party_id else None,
        "data_origin": day.data_origin(case.account_id) if case.account_id else None,
        "proposals": [{
            "id": p.id, "card_version": p.card_version, "option": p.option, "amount": float(p.amount),
            "parts": parts_view(day.flows, p), "label": _label(cards, p),
            "reason": p.reason, "status": _status(day, p), "proposed_by": person(users[p.proposed_by_id]),
            "proposed_at": p.proposed_at, "decided_by": person(users.get(p.decided_by_id)),
            "decided_at": p.decided_at, "decision_reason": p.decision_reason} for p in proposals],
        "payments": _payments(day, case, cards, proposals),
        "funding_to_confirm": [{
            "id": f.id, "reference": f.reference, "amount": float(f.amount), "due_at": f.due_at,
        } for f in day.open_funding(case) if day.not_confirmed(f)],
        "out_of_date": _why_out_of_date(day, proposals, events),
        "opening_question": question_for(day, case),
        "opening_difference": opening_question(day, case),
        "timeline": [{"id": e.id, "move": e.move, "by": e.by, "at": e.at, "text": e.text,
                      "evidence": e.evidence} for e in events],
        "investigation": investigation_view(investigations[-1]) if investigations else None,
        "investigating": agent_jobs.is_busy(case_id),
        "messages": [{"id": m.id, "text": m.text, "received_at": m.received_at, "read_by": m.category_by,
                      "category": CATEGORIES.get(m.category or "", "Not read yet")} for m in messages],
        "suggested_matches": [{
            "id": m.id, "rule": m.rule, "reason": m.reason, "amount": float(m.amount),
            "reference": next((v.reference for v in day.movements if v.id == m.movement_id), ""),
        } for m in matches if m.status == "suggested"],
        "outcome": {"predicted": outcomes[0].predicted and float(outcomes[0].predicted),
                    "shortfall_happened": outcomes[0].shortfall_happened,
                    "actual_cost": float(outcomes[0].actual_cost), "note": outcomes[0].note} if outcomes else None,
        "similar": similar and {
            "case": similar.case_ref, "old": similar.old_value, "new": similar.new_value,
            "reason": similar.reason_text or MARK_REASONS.get(similar.reason_code, ""),
            "by": similar.user_name, "at": similar.at},
        "why_marked": _why_marked(case, model),
        "can": _what_can_i_do(day, case, card, user),
        "reasons": {"mark": MARK_REASONS, "dismiss": DISMISS_REASONS},
    }


def _plan_version(day: Day, case: Case, card: DecisionCard | None) -> int | None:
    """The plan that this card belongs to, while one plan for each account decides."""
    plan = day.plans.get(case.account_id) if day.planner_on and card and "joint" in card.inputs else None
    return plan and plan.version


def _status(day: Day, proposal: Proposal) -> str:
    """What the decision means now. The saved approval itself never changes."""
    status = day.status_of(proposal)
    unseen = status == "approved" and any(day.not_confirmed(f) for f in _funding(day, proposal))
    return "not_confirmed" if unseen else status


def _funding(day: Day, proposal: Proposal) -> list[ExpectedFlow]:
    names = funding_references(proposal)
    return [f for f in day.flows.values() if f.reference in names]


def _payments(day: Day, case: Case, cards: list[DecisionCard], proposals: list[Proposal]) -> list[dict]:
    """One line for each payment that was short in this case: who decided what, and what the bank confirmed."""
    users, rows = day.reference.users, []
    for link in day.payments_of(case):
        payment = day.flows.get(link.payment_id)
        about = [p for p in proposals if p.payment_id == link.payment_id]
        decided = [p for p in about if p.status in ("approved", "failed")]
        last = (decided or about or [None])[-1]
        approver = users.get(last.decided_by_id) if last and last in decided else None
        states = {_flow_state(day, f) for p in decided for f in _funding(day, p)} - {"failed"}
        rows.append({
            "id": link.payment_id, "reference": payment.reference if payment else "",
            "due_at": payment and payment.due_at,
            "amount": float(payment.amount) if payment else 0.0, "gap": float(link.shortfall),
            "decision": _label(cards, last) if last else None, "status": _status(day, last) if last else None,
            "proposed_by": users[last.proposed_by_id].name if last else None,
            "approved_by": approver.name if approver else None,
            "funding": next((s for s in ("not_confirmed", "waiting", "arrived") if s in states), None),
            "result": link.result or "waiting"})
    return rows


def _flow_state(day: Day, flow: ExpectedFlow) -> str:
    if day.not_confirmed(flow):
        return "not_confirmed"
    return {"open": "waiting", "settled": "arrived"}.get(flow.status, "failed")


def _why_out_of_date(day: Day, proposals: list[Proposal], events: list[CaseEvent]) -> str | None:
    """Only while the newest decision is the one that is out of date."""
    if not proposals or day.status_of(proposals[-1]) != "stale":
        return None
    return next((e.text for e in reversed(events) if e.move == "stale"), None)


def _label(cards: list[DecisionCard], proposal: Proposal) -> str:
    """The option in the words of the card that it was proposed on."""
    card = next(c for c in cards if c.version == proposal.card_version)
    return next(o["label"] for o in card.result["options"] if o["id"] == proposal.option)


def _decided_card(cards: list[DecisionCard], proposals: list[Proposal]) -> dict | None:
    """The card that people decided on. After approval the newest card shows no shortfall any more."""
    last = next((p for p in reversed(proposals) if p.status in ("approved", "failed")), None)
    return card_view(next(c for c in cards if c.version == last.card_version)) if last else None


def card_view(card: DecisionCard) -> dict:
    inputs = card.inputs
    return {
        **card.result,
        "version": card.version,
        "made_at": card.made_at,
        "kind": inputs["kind"],
        "balance": inputs.get("balance"),
        "payment": inputs.get("payment"),
        "joint": "joint" in inputs,
        "receipts": inputs.get("receipts", []),
        "arrival_facts": inputs.get("arrival_facts", []),
        "feed_ok": inputs.get("feed_ok", True),
        "many_late": inputs.get("many_late", False),
        "forecast_model": inputs.get("forecast_model"),
        "forecast_history": inputs.get("forecast_history"),
        "explain": card_explained(card),
    }


def investigation_view(row: Investigation) -> dict:
    return {"id": row.id, "made_at": row.made_at, "mode": row.mode, "model": row.model, "cause": row.cause,
            "claims": row.claims, "rejected_claims": row.rejected_claims, "draft": row.draft,
            "tool_calls": row.tool_calls, "records": row.records, "checks": CHECKS, "seconds": float(row.seconds),
            "note": row.note}


def _why_marked(case, model: dict | None) -> str:
    if case.critical_by == "person":
        return "A person set this mark."
    if case.critical_by == "model" and model:
        reasons = ", ".join(why(model, case.features)) or LABELS["amount_size"]
        return f"Learned from past reviews. Main reasons: {reasons}."
    if case.critical:
        return "Fixed rule: a payment with a fixed deadline could fail."
    return "Fixed rule: no payment with a fixed deadline is at risk."


def _what_can_i_do(day: Day, case, card, user: User) -> dict:
    is_open = case.step != "closed"
    waiting, approved = day.pending_proposal(case), day.approved_proposal(case)
    decided = card is not None and any(p.card_version == card.version for p in day.live_decisions(case))
    has_choice = bool(card and any(o["available"] for o in card.result["options"]))
    # Only the answer to its question ends such a review.
    held = day.held_entry(case.movement_id) is not None
    asks = held or case.type in QUESTIONS
    owner = user.id == case.owner_id or user.role in (OWNER_ROLE[case.type], "senior")
    return {
        "propose": is_open and has_choice and not waiting and not decided and may(user, "propose")
        and case.step != ACCEPTING,
        "answer": waiting.id if waiting and may(user, "approve") and waiting.proposed_by_id != user.id else None,
        "confirm_funding": is_open and may(user, "confirm_funding")
        and any(day.not_confirmed(f) for f in day.open_funding(case)),
        "review": is_open and may(user, "review"),
        "answer_twice": is_open and case.type == "payout_twice" and may(user, "match"),
        "answer_difference": may(user, "check_statement") and opening_question(day, case) is not None,
        "dismiss": is_open and not asks and may(user, "review") and not approved
        and (not case.critical or user.role == "senior"),
        "answer_opening": is_open and held and may(user, "review") and (not case.critical or user.role == "senior"),
        "finish": is_open and owner and not held and case.type in MONEY_CASES
        and case.step != ACCEPTING,
        "accept": is_open and owner and case.step == ACCEPTING,
        "match": is_open and may(user, "match"),
    }
