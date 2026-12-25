"""
File:    app/api/v1/value/services/value_report.py
Feature: Value (8)
Purpose: Collects today's cases, decisions and results for the business value screen.
Moved:   from app/value/service.py. Only the imports changed.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.api.v1.cases.services.outcomes import finished_cost
from app.api.v1.decision.services.cost_calculator import FUNDING
from app.api.v1.value.services.savings_calculator import CaseFacts, one_for_each_payment, totals
from app.api.v1.value.services.value_explain import value_explained
from app.core.database import read_together
from app.core.money import money
from app.models import Case, CasePayment, DecisionCard
from app.worker.day import Day
from app.worker.earlier import check_day, limits, today_of
from app.worker.engine import read_clock


def value_today(on: date | None = None) -> dict:
    """In a live system a case counts once, on the day on which it was opened."""
    now, cards = read_together(
        read_clock,
        lambda s: list(s.execute(select(DecisionCard.case_id, DecisionCard.version, DecisionCard.result,
                                        DecisionCard.inputs["payment"]["id"].as_integer())
                                 .order_by(DecisionCard.case_id, DecisionCard.version))),
    )
    if on:
        check_day(on, now["now"])
    start, end = limits(on or today_of(now["now"]))
    day = Day(None, now["now"])
    if day.live:
        ours = {c.id for c in day.cases.values() if start <= c.opened_at < end}
        day = Day(None, now["now"], ours)
        day.cases = {key: c for key, c in day.cases.items() if c.id in ours}
    versions: dict[tuple[int, int | None], list[tuple[int, dict]]] = defaultdict(list)
    for case_id, version, result, payment_id in cards:
        versions[case_id, payment_id].append((version, result))
    cases = {c.id: c for c in day.cases.values()}
    facts = [_facts(day, c, link, versions[c.id, link.payment_id])
             for c in cases.values() if c.type != "wrong_amount" for link in day.payments_of(c)]
    values = one_for_each_payment(facts)
    figures = totals(values)
    return {
        "now": day.now,
        "origin": _origin(day, cases.values()),
        "totals": figures,
        "explain": value_explained(figures, day.settings),
        "cases": [{**_row(v), **_people(day, cases[v.facts.case_id], v.facts.payment_id,
                                             versions[v.facts.case_id, v.facts.payment_id])} for v in values],
        "holds": [_hold(day, c) for c in cases.values() if c.type == "wrong_amount" and c.id in day.cards],
    }


def _origin(day: Day, cases) -> str:
    """Real, mixed or made-up: where the money of these cases was seen."""
    found = {day.data_origin(c.account_id) for c in cases if c.account_id}
    return found.pop() if len(found) == 1 else "mixed" if found else "made-up"


def _facts(day: Day, case: Case, link: CasePayment, cards: list[tuple[int, dict]]) -> CaseFacts:
    """One payment of one case. A case can hold several payments, and each has its own decision and result."""
    # A plan can fail half way. Its finished steps were real, so they count with the decision that came after.
    halves = [p for p in day.failed_proposals(case, link.payment_id) if finished_cost(day, p)]
    live = day.live_decisions(case, link.payment_id)
    decided = halves[0] if halves else next(reversed(live), None)
    short = [(version, result) for version, result in cards if result["shortfall"] > 0]
    # After funding is approved, a new card shows no shortfall. So use the card that people decided on.
    card = next((r for version, r in short if decided and version == decided.card_version), short[-1][1])
    fixing = [p for p in live if p.option in FUNDING]
    price = sum((finished_cost(day, p) for p in halves), Decimal(0))
    for fix in fixing:
        chosen = next(r for version, r in cards if version == fix.card_version)
        price += money(next(o["cost_if_needed"] for o in chosen["options"] if o["id"] == fix.option))
    payment, first = day.flows.get(link.payment_id), day.payments_of(case)[0] is link
    return CaseFacts(
        case_id=case.id, title=case.title, currency=day.reference.accounts[case.account_id].currency,
        payment_id=link.payment_id, is_open=case.step != "closed" and link.result is None,
        shortfall=money(card["shortfall"]), cost_if_missed=money(card["cost_of_failing"] or 0), cost_of_fix=price,
        funded=bool(fixing or halves), opened_at=case.opened_at if first else link.linked_at,
        decided_at=decided.decided_at if decided else None,
        shortfall_happened=link.shortfall_happened if link.result else None,
        payment_failed=bool(payment and payment.status == "failed"))


def _row(value) -> dict:
    f = value.facts
    return {"id": f.case_id, "title": f.title, "currency": f.currency, "result": value.result,
            "shortfall": float(f.shortfall), "cost_if_missed": float(f.cost_if_missed),
            "cost_of_fix": float(f.cost_of_fix), "funded": f.funded, "cost_avoided": float(value.cost_avoided),
            "minutes_to_decide": value.minutes_to_decide, "counted_with": value.counted_with}


def _people(day: Day, case: Case, payment_id: int | None, cards: list[tuple[int, dict]]) -> dict:
    """The payment, and who decided what. The same words as on the case."""
    payment, users = day.flows.get(payment_id), day.reference.users
    decided = next(reversed(day.live_decisions(case, payment_id)), None)
    card = next((r for version, r in cards if decided and version == decided.card_version), None)
    label = next((o["label"] for o in card["options"] if o["id"] == decided.option), decided.option) if card else None
    return {"payment": payment.reference if payment else "", "decision": label,
            "proposed_by": users[decided.proposed_by_id].name if decided else None,
            "approved_by": users[decided.decided_by_id].name if decided and decided.decided_by_id else None}


def _hold(day: Day, case: Case) -> dict:
    """Payments stopped before release. Their amounts are never added to cost avoided."""
    card, approved = day.cards[case.id].result, day.approved_proposal(case)
    return {"id": case.id, "title": case.title, "currency": day.reference.accounts[case.account_id].currency,
            "actual": card.get("actual"), "scheduled": card.get("scheduled"),
            "decision": approved.option if approved else None}
