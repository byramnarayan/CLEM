"""
File:    app/api/v1/cases/services/decision_step.py
Feature: Case handling (5)
Purpose: Every proposal and approval goes through here. The person must have seen the card as it is now.
"""
from collections.abc import Callable

from app.api.v1.cases.services.case_view import card_view
from app.core.errors import Conflict
from app.worker.engine import change_if_current
from app.worker.pipeline import Pipeline


def decide_on(case_id: int, card_version: int, action: Callable[[Pipeline], object]) -> None:
    def refusal(pipeline: Pipeline) -> Conflict | None:
        card = pipeline.day.cards.get(case_id)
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
    return error
