"""
File:    app/api/v1/agent/services/tools/readonly_tools.py
Feature: AI agent (6)
Purpose: The agent's tools. They only read. There is no tool that can change or send anything.
Moved:   from app/agent/tools/catalog.py. Only the imports changed.
"""
from collections.abc import Callable
from dataclasses import dataclass
from statistics import median

from app.api.v1.agent.services.tools.snapshot import MOST_RECORDS, Snapshot, flow_record
from app.core.clock import show_time


@dataclass(frozen=True)
class Tool:
    name: str
    help: str
    run: Callable[[Snapshot], list[dict]]


def decision_card(shot: Snapshot) -> list[dict]:
    card = shot.card
    if card is None:
        return []
    r, account = card.result, shot.case.account_id
    record = {"id": f"CARD-{card.case_id}.{card.version}", "advice": card.headline, "causes": r["causes"],
              "notes": r["notes"], "decide_by": show_time(card.decide_by) if card.decide_by else None}
    if account:
        record["shortfall"] = shot.money(r["shortfall"], account)
    if card.inputs.get("payment"):
        payment = card.inputs["payment"]
        record["payment_at_risk"] = {
            "reference": payment["reference"], "amount": shot.money(payment["amount"], account),
            "fixed_deadline": payment["hard_deadline"]}
        record["chance_of_shortfall"] = f"{round((r['chance'] or 0) * 100)}%"
    if card.inputs["kind"] == "amount":
        record["payment_says"] = shot.money(card.inputs["amount"], account)
        planned = card.inputs["scheduled"]
        record["schedule_says"] = shot.money(planned, account) if planned is not None else None
    return [record]


def this_cash_flow(shot: Snapshot) -> list[dict]:
    return [flow_record(shot, shot.flow)] if shot.flow else []


def past_delays(shot: Snapshot) -> list[dict]:
    party_id = shot.party_id
    delays = shot.day.reference.delays.get(party_id, []) if party_id else []
    if not delays:
        return []
    return [{
        "id": f"HIST-{party_id}", "bank": shot.party(party_id), "what_this_is": "history before today",
        "where_it_comes_from": f"{shot.day.reference.delays_from(party_id)} history",
        "receipts_on_earlier_days": len(delays),
        "within_30_minutes": sum(d <= 30 for d in delays),
        "31_to_90_minutes": sum(30 < d <= 90 for d in delays),
        "more_than_90_minutes": sum(d > 90 for d in delays), "middle_delay_minutes": round(median(delays)),
    }]


def receipts_today(shot: Snapshot) -> list[dict]:
    rows = [f for f in shot.day.flows.values()
            if f.direction == "in" and f.kind != "funding" and f.due_at <= shot.day.now]
    return [flow_record(shot, f) for f in rows][-MOST_RECORDS:]


def account_movements(shot: Snapshot) -> list[dict]:
    rows = [m for m in shot.day.movements
            if m.account_id == shot.case.account_id and m.status != "unscheduled"]
    return [{
        "id": f"MV-{m.id}", "direction": "in" if m.direction == "in" else "out",
        "amount": shot.money(m.amount, m.account_id), "reference": m.reference,
        "bank": shot.party(m.counterparty_id), "status": m.status,
        "time": show_time(m.booked_at) if m.booked_at else "not given",
    } for m in rows][-MOST_RECORDS:]


def feed_status(shot: Snapshot) -> list[dict]:
    return [{
        "id": f"FD-{f.id}", "feed": f.name, "state": f.state, "last_signal": show_time(f.last_heartbeat),
        "limit_minutes": f.limit_minutes,
    } for f in shot.day.feeds.values()]


def bank_messages(shot: Snapshot) -> list[dict]:
    return [{
        "id": f"EV-{m.event_id}", "bank": shot.party(m.counterparty_id), "time": show_time(m.received_at),
        "topic": m.category, "text_from_outside": m.text[:1500],
    } for m in shot.messages if shot.party_id is None or m.counterparty_id == shot.party_id]


TOOLS: dict[str, Tool] = {t.name: t for t in (
    Tool("get_decision_card", "CLEM's current card for this case: the shortfall, causes and advice.", decision_card),
    Tool("get_this_cash_flow", "The expected receipt or payment that this case is about.", this_cash_flow),
    Tool("get_past_delays", "How late this bank's past receipts were.", past_delays),
    Tool("get_receipts_today", "Every receipt already due today, with its bank and clearing agent. "
         "Use it to see whether several late receipts share one cause.", receipts_today),
    Tool("get_account_movements", "Cash that moved on this account today.", account_movements),
    Tool("get_feed_status", "Whether each bank feed is working.", feed_status),
    Tool("get_bank_messages", "Free text messages from this bank.", bank_messages),
)}
