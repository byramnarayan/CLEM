"""Collects the facts for a decision card. The result is saved with the card."""
from datetime import datetime, timedelta
from decimal import Decimal

from app.estimates.arrival.estimator import arrival_chance
from app.estimates.arrival.stress import many_are_late
from app.estimates.flows.service import SLOT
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
        if flow.direction == "in" and flow.kind != "funding" and flow.due_at < now:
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


def spare_cash(day: Day, account_id: int) -> dict:
    """The most cash we can move from one of our other accounts in the same currency."""
    mine = day.reference.accounts[account_id]
    best = {"account": None, "account_id": None, "amount": 0.0}
    for other in day.reference.accounts.values():
        if other.id == mine.id or other.currency != mine.currency or not day.feed_ok(other.id):
            continue
        leaving = sum((f.remaining for f in day.open_flows(other.id, "out")), Decimal(0))
        spare = day.balance(other.id) - leaving - day.setting("cash_buffer")
        forecast = day.forecasts.get(other.id)
        if forecast:  # plan for the low end of the forecast
            spare += Decimal(str(round(min(0.0, sum(s["low"] for s in forecast.slots)), 2)))
        if spare > best["amount"]:
            best = {"account": other.name, "account_id": other.id,
                    "amount": float(spare)}
    return best


def funding_inputs(day: Day, account_id: int, now: datetime) -> dict:
    """Facts for the first payment on this account that may be short of cash."""
    payments = [f for f in day.open_flows(account_id, "out") if f.due_at >= now]
    chosen = None
    for payment in payments:
        inputs = _for_payment(day, account_id, payment, now)
        chosen = chosen or inputs
        middle = sum(s["middle"] for s in inputs["unscheduled"])
        planned = sum(r["amount"] for r in inputs["receipts"] if not r["late"])
        if inputs["certain"] + middle + planned < 0:
            return inputs
    return chosen or _for_payment(day, account_id, None, now)


def _for_payment(day: Day, account_id: int, payment: ExpectedFlow | None, now: datetime) -> dict:
    account = day.reference.accounts[account_id]
    until = payment.due_at if payment else now
    certain = day.balance(account_id)
    receipts, facts = [], []
    if payment:
        certain -= sum((f.remaining for f in day.open_flows(account_id, "out")
                        if f.due_at <= until), Decimal(0))
    for flow in day.open_flows(account_id, "in"):
        if flow.due_at > until or not payment:
            continue
        if flow.kind == "funding":  # approved by two people and confirmed as available
            if now <= flow.due_at + timedelta(minutes=float(day.setting("confirm_minutes"))):
                certain += flow.remaining
            continue
        party = day.reference.parties[flow.counterparty_id]
        group = [d for p in day.reference.parties.values() if p.group_name == party.group_name
                 for d in day.reference.delays.get(p.id, [])]
        waited, left = _minutes(now - flow.due_at), _minutes(until - now)
        chance = arrival_chance(day.reference.delays.get(party.id, []), group, waited, left)
        late = is_late(day, flow, now)
        receipts.append({"id": flow.id, "label": flow.reference, "amount": float(flow.remaining),
                         "late": late, "chance": chance.chance, "low": chance.low,
                         "high": chance.high})
        if late:
            facts.append({"party": party.name, "flow_id": flow.id, "waited": round(waited),
                          "left": round(left), **chance.as_dict()})
    unscheduled, model = _unscheduled(day, account_id, now, until) if payment else ([], "none")
    return {
        "kind": "funding",
        "now": now.isoformat(),
        "account": account.name,
        "currency": account.currency,
        "balance": float(day.balance(account_id)),
        "certain": float(certain),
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
        "spare_cash": spare_cash(day, account_id),
        "settings": _settings(day),
    }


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
