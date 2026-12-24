"""
File:    app/api/v1/value/services/value_report.py
Feature: Value (8)
Purpose: Collects today's cases, decisions and results for the business value screen.
Moved:   from app/value/service.py. Only the imports changed.
"""
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select

from app.api.v1.cases.services.outcomes import finished_cost
from app.api.v1.decision.services.cost_calculator import FUNDING
from app.api.v1.value.services.savings_calculator import CaseFacts, one_for_each_payment, totals
from app.api.v1.value.services.value_explain import value_explained
from app.core.database import read_together
from app.core.money import money
from app.models import Case, DecisionCard, Outcome
from app.worker.day import Day
from app.worker.engine import read_clock


def value_today() -> dict:
    now, cards, outcomes = read_together(
        read_clock,
        lambda s: list(s.execute(select(DecisionCard.case_id, DecisionCard.version, DecisionCard.result)
                                 .order_by(DecisionCard.case_id, DecisionCard.version))),
        lambda s: {o.case_id: o for o in s.scalars(select(Outcome))},
    )
    day = Day(None, now["now"])
    versions: dict[int, list[tuple[int, dict]]] = defaultdict(list)
    for case_id, version, result in cards:
        versions[case_id].append((version, result))
    cases = {c.id: c for c in day.cases.values()}
    facts = [f for c in cases.values() if c.type != "wrong_amount"
             and (f := _facts(day, c, versions[c.id], outcomes.get(c.id)))]
    values = one_for_each_payment(facts)
    figures = totals(values)
    return {
        "now": day.now,
        "totals": figures,
        "explain": value_explained(figures, day.settings),
        "cases": [_row(v) for v in values],
        "holds": [_hold(day, c) for c in cases.values() if c.type == "wrong_amount" and c.id in day.cards],
    }


def _facts(day: Day, case: Case, cards: list[tuple[int, dict]], outcome: Outcome | None) -> CaseFacts | None:
    approved = day.approved_proposal(case)
    # A plan can fail half way. Its finished steps were real, so they count with the decision that came after.
    halves = [p for p in day.failed_proposals(case) if finished_cost(day, p)]
    decided = halves[0] if halves else approved
    short = [(version, result) for version, result in cards if result["shortfall"] > 0]
    if not short:
        return None  # no payment was ever at risk
    # After funding is approved, a new card shows no shortfall. So use the card that people decided on.
    card = next((r for version, r in short if decided and version == decided.card_version), short[-1][1])
    fixing = approved if approved and approved.option in FUNDING else None
    funded = bool(fixing or halves)
    price = sum((finished_cost(day, p) for p in halves), Decimal(0))
    if fixing:
        chosen = next(r for version, r in cards if version == fixing.card_version)
        price += money(next(o["cost_if_needed"] for o in chosen["options"] if o["id"] == fixing.option))
    payment = day.flows.get(case.payment_id) if case.payment_id else None
    return CaseFacts(
        case_id=case.id, title=case.title, currency=day.reference.accounts[case.account_id].currency,
        payment_id=case.payment_id, is_open=case.step != "closed", shortfall=money(card["shortfall"]),
        cost_if_missed=money(card["cost_of_failing"] or 0), cost_of_fix=price,
        funded=funded, opened_at=case.opened_at, decided_at=decided.decided_at if decided else None,
        shortfall_happened=outcome.shortfall_happened if outcome else None,
        payment_failed=bool(payment and payment.status == "failed"))


def _row(value) -> dict:
    f = value.facts
    return {"id": f.case_id, "title": f.title, "currency": f.currency, "result": value.result,
            "shortfall": float(f.shortfall), "cost_if_missed": float(f.cost_if_missed),
            "cost_of_fix": float(f.cost_of_fix), "funded": f.funded, "cost_avoided": float(value.cost_avoided),
            "minutes_to_decide": value.minutes_to_decide, "counted_with": value.counted_with}


def _hold(day: Day, case: Case) -> dict:
    """Payments stopped before release. Their amounts are never added to cost avoided."""
    card, approved = day.cards[case.id].result, day.approved_proposal(case)
    return {"id": case.id, "title": case.title, "currency": day.reference.accounts[case.account_id].currency,
            "actual": card.get("actual"), "scheduled": card.get("scheduled"),
            "decision": approved.option if approved else None}
