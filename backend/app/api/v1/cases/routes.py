"""
File:    app/api/v1/cases/routes.py
Feature: Case handling (5)
Moved:   from app/api/routes/cases.py. Only the imports changed.
"""
from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser
from app.api.schemas.requests import Answer
from app.api.v1.agent.services.agent_jobs import agent_jobs
from app.api.v1.cases.schemas import (
    DifferenceAnswer,
    Dismiss,
    LenderAnswer,
    MarkReview,
    Note,
    OpeningAnswer,
    Opinion,
    ProposalAnswer,
    Propose,
    SamePayout,
    WhatIf,
)
from app.api.v1.cases.services import approval as decide
from app.api.v1.cases.services import feedback, funding_check, opening_question, review
from app.api.v1.cases.services.case_view import case_detail, list_cases
from app.api.v1.cases.services.decision_step import decide_on
from app.api.v1.decision.services.advice_rules import decide as make_card
from app.api.v1.decision.services.what_if import what_if
from app.api.v1.facts.services.openings import answer_opening
from app.api.v1.facts.services.same_payout import answer_twice
from app.core.database import read_together
from app.core.errors import ClemError, NotFound
from app.models import DecisionCard
from app.worker.day import Day
from app.worker.earlier import check_day
from app.worker.engine import change_now, read_clock

router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get("")
def cases(user: CurrentUser, day: date | None = None) -> dict:
    """In a live system `day` can be an earlier day. Every case is shown as it is now."""
    now = read_together(read_clock)[0]["now"]
    if day:
        check_day(day, now)
    return {"now": now, "cases": list_cases(Day(None, now), day)}


@router.get("/{case_id}")
def case(case_id: int, user: CurrentUser) -> dict:
    return case_detail(case_id, user)


@router.post("/{case_id}/confirm")
def confirm(case_id: int, body: Note, user: CurrentUser) -> dict:
    change_now(lambda p: review.confirm(p, user, case_id, body.note))
    return {"ok": True}


@router.post("/{case_id}/dismiss")
def dismiss(case_id: int, body: Dismiss, user: CurrentUser) -> dict:
    change_now(lambda p: review.dismiss(p, user, case_id, body.reason_code, body.reason))
    return {"ok": True}


@router.post("/{case_id}/opening-balance")
def answer_opening_question(case_id: int, body: OpeningAnswer, user: CurrentUser) -> dict:
    """Is the held money already in the opening balance? Only "no" adds it, and only once."""
    change_now(lambda p: opening_question.answer_question(p, user, case_id, body.answer))
    return {"ok": True}


@router.post("/{case_id}/opening-difference")
def answer_opening_difference(case_id: int, body: DifferenceAnswer, user: CurrentUser) -> dict:
    """The bank has another opening balance than CLEM. The senior takes the figure of the bank, or keeps ours."""
    change_now(lambda p: answer_opening(p, user, case_id, body.answer, body.reason))
    return {"ok": True}


@router.post("/{case_id}/same-payout")
def answer_same_payout(case_id: int, body: SamePayout, user: CurrentUser) -> dict:
    """A repeating payout and the plan hold a payment that looks the same. Is it one payment, or are there two?"""
    change_now(lambda p: answer_twice(p, user, case_id, body.same, body.reason))
    return {"ok": True}


@router.post("/{case_id}/propose")
def propose(case_id: int, body: Propose, user: CurrentUser) -> dict:
    decide_on(case_id, body.card_version, lambda p: decide.propose(
        p.day, user, case_id, body.card_version, body.option, body.reason), body.plan_version)
    return {"ok": True}


@router.post("/{case_id}/proposals/{proposal_id}/answer")
def answer(case_id: int, proposal_id: int, body: ProposalAnswer, user: CurrentUser) -> dict:
    decide_on(case_id, body.card_version, lambda p: decide.answer(
        p.day, user, case_id, proposal_id, body.approve, body.reason, body.card_version), body.plan_version)
    return {"ok": True}


@router.post("/{case_id}/funding/{funding_id}/answer")
def answer_lender(case_id: int, funding_id: int, body: LenderAnswer, user: CurrentUser) -> dict:
    """What the lender said about approved money that no bank record shows."""
    change_now(lambda p: funding_check.record_answer(
        p.day, user, case_id, funding_id, body.paid, body.reason, body.contact))
    return {"ok": True}


@router.post("/{case_id}/finish")
def finish(case_id: int, body: Note, user: CurrentUser) -> dict:
    change_now(lambda p: review.finish(p, user, case_id, body.note))
    return {"ok": True}


@router.post("/{case_id}/accept")
def accept(case_id: int, body: Note, user: CurrentUser) -> dict:
    change_now(lambda p: review.accept(p, user, case_id, body.note))
    return {"ok": True}


@router.post("/{case_id}/mark")
def mark(case_id: int, body: MarkReview, user: CurrentUser) -> dict:
    """Agree with, or correct, the critical mark."""
    change_now(lambda p: feedback.review_mark(p.day, user, case_id, body.critical, body.reason_code, body.reason))
    return {"ok": True}


@router.post("/{case_id}/opinion")
def opinion(case_id: int, body: Opinion, user: CurrentUser) -> dict:
    save = feedback.review_advice if body.about == "advice" else feedback.review_explanation
    change_now(lambda p: save(p.day, user, case_id, body.useful, body.reason))
    return {"ok": True}


@router.post("/{case_id}/matches/{match_id}/answer")
def answer_match(case_id: int, match_id: int, body: Answer, user: CurrentUser) -> dict:
    change_now(lambda p: review.answer_match(p, user, match_id, body.approve, body.reason))
    return {"ok": True}


@router.post("/{case_id}/investigate")
def investigate(case_id: int, user: CurrentUser) -> dict:
    """Starts the agent. The answer appears on the case when it is ready."""
    return {"started": agent_jobs.ask(case_id)}


def _card(case_id: int, version: int) -> DecisionCard:
    card = read_together(lambda s: s.scalar(select(DecisionCard).where(
        DecisionCard.case_id == case_id, DecisionCard.version == version)))[0]
    if card is None:
        raise NotFound("This card")
    return card


@router.get("/{case_id}/cards/{version}/check")
def check_card(case_id: int, version: int, user: CurrentUser) -> dict:
    """Rebuild a saved card from its saved facts. The two must be the same."""
    card = _card(case_id, version)
    again = make_card(card.inputs)
    return {"same": again == card.result, "saved": card.headline, "rebuilt": again["headline"],
            "facts": card.inputs}


@router.post("/{case_id}/what-if")
def try_what_if(case_id: int, body: WhatIf, user: CurrentUser, version: int) -> dict:
    """Try other numbers. Nothing is saved."""
    card = _card(case_id, version)
    if card.inputs["kind"] != "funding" or not card.inputs["payment"]:
        raise ClemError("This card has no numbers to try.", "no_what_if")
    return what_if(card.inputs, body.chance_not_arriving, body.cost_of_failing, body.borrowing_rate)
