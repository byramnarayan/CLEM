"""
File:    app/api/v1/decision/services/inputs.py
Feature: Decision card (4)
Purpose: Collects the facts for a decision card. The result is saved with the card.
Moved:   from app/decision/inputs.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.api.v1.decision.services.plan_facts import cash_after, flexible_payments, spare_accounts
from app.api.v1.estimates.services.arrival_chance import arrival_chance
from app.api.v1.estimates.services.arrival_stress import many_are_late
from app.api.v1.estimates.services.forecaster import SLOT
from app.models import ExpectedFlow, PaymentInstruction
from app.worker.day import Day


def _minutes(gap: timedelta) -> float:
    return gap.total_seconds() / 60


def _settings(day: Day) -> dict:
    return {key: None if value is None else float(value) for key, value in day.settings.items()}


def is_late(day: Day, flow: ExpectedFlow, now: datetime) -> bool:
    wait = timedelta(minutes=day.reference.parties[flow.counterparty_id].tolerance_minutes)
    return flow.direction == "in" and flow.status == "open" and now >= flow.due_at + wait


def many_late_today(day: Day, now: datetime) -> bool:
    seen = []
    for flow in day.flows.values():
        if flow.direction == "in" and flow.kind != "funding" and day.start <= flow.due_at < now:
            end = min(flow.settled_at or now, now)
            seen.append((day.reference.delays.get(flow.counterparty_id, []),
                         _minutes(end - flow.due_at)))
    return many_are_late(seen)


def _unscheduled(day: Day, account_id: int, now: datetime, until: datetime) -> tuple[list[dict], str]:
    forecast = day.forecasts.get(account_id)
    if forecast is None:
        return [], "none"
    slots = []
    for slot in forecast.slots:
        start = datetime.fromisoformat(slot["start"])
        overlap = min(start + SLOT, until) - max(start, now)
        share = overlap / SLOT
        if share > 0:
            slots.append({k: round(slot[k] * share, 2) for k in ("low", "middle", "high")})
    return slots, forecast.model


def spare_cash(sources: list[dict]) -> dict:
    """The most cash we can move from one of our other accounts."""
    return sources[0] if sources else {"account": None, "account_id": None, "amount": 0.0}


def funding_inputs(day: Day, account_id: int, now: datetime) -> dict:
    """Facts for the first payment on this account that may be short of cash."""
    payments = [f for f in day.open_flows(account_id, "out") if f.due_at >= now]
    # When no payment is short, the card is about the one whose approved money nobody can see.
    unseen = {d.payment_id for f in day.open_flows(account_id, "in") if day.not_confirmed(f)
              and (d := day.proposal_of(f))}
    payments_unseen, chosen = [p for p in payments if p.id in unseen], None
    for payment in payments:
        inputs = _for_payment(day, account_id, payment, now)
        chosen = chosen or inputs
        middle = sum(s["middle"] for s in inputs["unscheduled"])
        planned = sum(r["amount"] for r in inputs["receipts"] if not r["late"])
        if inputs["certain"] + middle + planned < 0:
            return inputs
    if payments_unseen:
        return _for_payment(day, account_id, payments_unseen[0], now)
    return chosen or _for_payment(day, account_id, None, now)


def payment_gap(day: Day, payment: ExpectedFlow, now: datetime) -> dict:
    """Facts for one payment, also when another one is short first."""
    return _for_payment(day, payment.account_id, payment, now)


def _for_payment(day: Day, account_id: int, payment: ExpectedFlow | None, now: datetime) -> dict:
    account = day.reference.accounts[account_id]
    until = payment.due_at if payment else now
    certain = day.balance(account_id)
    receipts, facts = [], []
    committed, unconfirmed, too_late = Decimal(0), Decimal(0), Decimal(0)
    for flow in day.open_flows(account_id, "in"):
        if flow.kind != "funding":
            continue
        # Approved by two people. The gap no longer holds this amount, but it is cash only when the bank confirms it.
        decision = day.proposal_of(flow)
        in_time = flow.due_at <= until
        if not in_time and not (payment and decision and decision.payment_id == payment.id):
            continue  # it is meant for a later payment
        certain += flow.remaining
        if day.not_confirmed(flow):
            unconfirmed += flow.remaining
        else:
            committed += flow.remaining
            too_late += 0 if in_time else flow.remaining
    if payment:
        certain -= sum((f.remaining for f in day.open_flows(account_id, "out")
                        if f.due_at <= until), Decimal(0))
    for flow in day.open_flows(account_id, "in"):
        if flow.due_at > until or not payment or flow.kind == "funding":
            continue
        party = day.reference.parties[flow.counterparty_id]
        own = day.reference.delays.get(party.id, [])
        group, group_from = day.reference.similar_delays(party)
        waited, left = _minutes(now - flow.due_at), _minutes(until - now)
        chance = arrival_chance(own, group, waited, left)
        late = is_late(day, flow, now)
        receipts.append({"id": flow.id, "label": flow.reference, "amount": float(flow.remaining),
                         "late": late, "chance": chance.chance, "low": chance.low,
                         "high": chance.high})
        if late:
            facts.append({"party": party.name, "flow_id": flow.id, "waited": round(waited),
                          "left": round(left), **chance.as_dict(), **_history(
                              chance.based_on, (own, day.reference.delays_from(party.id)), (group, group_from))})
    sources, held = spare_accounts(day, account_id), day.held_debits(account_id)
    failed, missing, old = day.statement_failed(account_id), day.missing_rows(account_id), day.old_opening(account_id)
    bank_differs = failed.reason if failed else day.opening_problem(account_id)
    unscheduled, model = _unscheduled(day, account_id, now, until) if payment else ([], "none")
    forecast = day.forecasts.get(account_id)
    knows = forecast.covariates if forecast else None
    return {
        "kind": "funding",
        "now": now.isoformat(),
        "account": account.name,
        "currency": account.currency,
        "balance": float(day.balance(account_id)),
        "certain": float(certain),
        "committed": float(committed),  # approved funding on its way. It is in "certain", and not in "balance"
        "not_confirmed": float(unconfirmed),  # approved funding that no bank record shows. Also in "certain"
        "too_late": float(too_late),  # the part of "committed" that comes after this payment is due
        "payment": payment and {
            "id": payment.id,
            "reference": payment.reference,
            "party": day.reference.parties[payment.counterparty_id].name,
            "amount": float(payment.remaining),
            "due_at": payment.due_at.isoformat(),
            "hard_deadline": payment.hard_deadline,
            "late_charge": None if payment.late_charge is None else float(payment.late_charge),
        },
        "receipts": receipts,
        "arrival_facts": facts,
        "unscheduled": unscheduled,
        "forecast_model": model,
        "feed_ok": day.feed_ok(account_id),
        "feed_silent_at": day.feed_silent_at(account_id).isoformat(),
        "many_late": many_late_today(day, now),
        "spare_cash": spare_cash(sources),
        # What a combined plan may use when no single option is enough. Older cards do not have these.
        "sources": sources,
        "delays": flexible_payments(day, payment, now) if payment else [],
        "later": cash_after(day, payment, now) if payment else [],
        "settings": _settings(day),
        "careful": True,  # advice uses the careful limit of the chance. Older cards used the average
        # Only when there are some, so older cards can still be rebuilt.
        **({"held_debits": {key: float(value) for key, value in held.items()}} if any(held.values()) else {}),
        **({"statement_failed": bank_differs} if bank_differs else {}),
        **({"missing_rows": {"plan": missing.plan, "movements": missing.movements}} if missing.total else {}),
        **({"old_opening": old.isoformat()} if old else {}),
        **({"forecast_history": {"source": day.reference.days_from(account_id),
                                 "days": len(day.reference.unscheduled.get(account_id, []))}} if unscheduled else {}),
        **({"forecast_knows": knows} if unscheduled and knows else {}),
    }


def _history(based_on: str, own: tuple[list, str], group: tuple[list, str]) -> dict:
    """Does the chance use your own past cases, or the made-up ones? Every screen that shows it must say so."""
    used = {"own history": own, "similar banks": group}.get(based_on)
    return {"history": used[1], "history_cases": len(used[0])} if used else {}


def amount_inputs(day: Day, instruction: PaymentInstruction, now: datetime) -> dict:
    account = day.reference.accounts[instruction.account_id]
    planned = day.flows.get(instruction.expected_id) if instruction.expected_id else None
    left_over = day.balance(account.id) - instruction.amount
    hard = [f for f in day.open_flows(account.id, "out")
            if f.hard_deadline and (planned is None or f.id != planned.id)]
    return {
        "kind": "amount",
        "now": now.isoformat(),
        "account": account.name,
        "currency": account.currency,
        "reference": instruction.reference,
        "amount": float(instruction.amount),
        "scheduled": float(planned.remaining) if planned else None,
        "release_at": instruction.release_at.isoformat(),
        "hard_deadline": instruction.hard_deadline,
        "blocks_hard_payment": bool(hard) and left_over < sum(f.remaining for f in hard),
        "settings": _settings(day),
    }
