"""
File:    app/api/v1/cases/services/decision_step.py
Feature: Case handling (5)
Purpose: Every proposal and approval goes through here. The person must have seen the card as it is now.
"""
from collections.abc import Callable

from app.api.v1.cases.services.case_view import card_view
from app.api.v1.decision.services.planner.plan_view import plan_shown
from app.core.errors import Conflict
from app.models import Plan
from app.worker.engine import change_if_current
from app.worker.pipeline import Pipeline


def decide_on(case_id: int, card_version: int, action: Callable[[Pipeline], object],
              plan_version: int | None = None) -> None:
    def refusal(pipeline: Pipeline) -> Conflict | None:
        card = pipeline.day.cards.get(case_id)
        plan = _plan(pipeline, case_id)
        if plan and plan.version != plan_version:
            return _with_card(Conflict("The plan for this account has changed. Please read the new plan first.",
                                       "stale_plan"), pipeline, case_id)
        if card is None or card.version == card_version:
            return None  # without a card, the action itself gives the right answer
        return _with_card(Conflict("The card has changed. Please read the new card first.", "stale_card"),
                          pipeline, case_id)

    def act(pipeline: Pipeline) -> None:
        try:
            action(pipeline)
        except Conflict as error:
            raise _with_card(error, pipeline, case_id) from None

    change_if_current(refusal, act)


def _with_card(error: Conflict, pipeline: Pipeline, case_id: int) -> Conflict:
    card = pipeline.day.cards.get(case_id)
    if card:
        error.details = {"card": card_view(card), "remaining_gap": card.result["shortfall"]}
        if plan := _plan(pipeline, case_id):
            error.details["plan"] = {"version": plan.version, "headline": plan.headline, **plan_shown(plan.result)}
    return error


def _plan(pipeline: Pipeline, case_id: int) -> Plan | None:
    """The plan behind the card of this case, while a plan decides."""
    card = pipeline.day.cards.get(case_id)
    if not pipeline.day.planner_on or card is None or "joint" not in card.inputs:
        return None
    case = next(c for c in pipeline.day.cases.values() if c.id == case_id)
    return pipeline.day.plans.get(case.account_id)
