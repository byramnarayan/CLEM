"""
File:    app/api/v1/simulator/services/fake_bank.py
Feature: Demo bank (12)
Purpose: The simulated bank. It sends messages, settles payments and answers approved requests.
Moved:   from app/simulator/bank.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.simulator.services.day_plan import cash
from app.api.v1.simulator.services.messages import camt054
from app.models import AppState, Feed, SimEvent
from app.worker.day import Day

RETRY = timedelta(minutes=5)


class SimulatedBank:
    def __init__(self, session: Session, plan: list[SimEvent], broken: list[str]) -> None:
        self.session = session
        self.plan = plan
        self.broken = broken
        session.add_all(plan)

    @staticmethod
    def read_plan(session: Session) -> list[SimEvent]:
        return list(session.scalars(
            select(SimEvent).where(SimEvent.done.is_(False)).order_by(SimEvent.due_at, SimEvent.id)))

    @staticmethod
    def read_broken(session: Session) -> list[str]:
        state = session.get(AppState, "broken_feeds")
        return state.value["codes"] if state else []

    def next_time(self, after: datetime) -> datetime | None:
        return min((e.due_at for e in self.plan if e.due_at > after and not e.done), default=None)

    def add(self, due_at: datetime, kind: str, label: str, payload: dict) -> None:
        event = SimEvent(due_at=due_at, kind=kind, label=label, payload=payload, done=False)
        self.session.add(event)
        self.plan.append(event)

    def heartbeats(self, feeds: list[Feed], now: datetime) -> None:
        for feed in feeds:
            if feed.code not in self.broken:
                feed.last_heartbeat = now

    def deliver(self, day: Day, now: datetime) -> None:
        """Send everything that is due, in order."""
        due = [e for e in self.plan if e.due_at <= now and not e.done]
        for event in sorted(due, key=lambda e: e.due_at):
            handler = {"cash": self._cash, "instruction": self._instruction,
                       "message": self._message, "settle": self._settle}[event.kind]
            handler(day, event, now)

    def _account_is_dark(self, day: Day, code: str) -> bool:
        account = day.reference.account_by_code[code]
        return day.feeds[account.feed_id].code in self.broken

    def _cash(self, day: Day, event: SimEvent, now: datetime) -> None:
        if self._account_is_dark(day, event.payload["account"]):
            return  # it waits here, and is read in order when the feed comes back
        self._send_cash(day, f"SIM-{event.id}", event.payload, event.due_at)
        event.done = True

    def _send_cash(self, day: Day, message_id: str, data: dict, at: datetime) -> None:
        account = day.reference.account_by_code[data["account"]]
        xml = camt054(message_id, data["account"], account.currency, data["direction"], data["amount"],
                      data["reference"], data["party"], at, data["unscheduled"], servicer_ref=message_id)
        day.save_events(read_message("camt.054", xml, account.correspondent))

    def _instruction(self, day: Day, event: SimEvent, now: datetime) -> None:
        day.save_events([NormalEvent("payment queue", f"SIM-{event.id}", "payment_instruction", event.due_at,
                                     event.payload)])
        event.done = True

    def _message(self, day: Day, event: SimEvent, now: datetime) -> None:
        day.save_events([NormalEvent("bank messages", f"SIM-{event.id}", "bank_message", event.due_at,
                                     event.payload)])
        event.done = True

    def _settle(self, day: Day, event: SimEvent, now: datetime) -> None:
        """The bank pays if the account has enough cash. CLEM never does this itself."""
        data = event.payload
        flow = next((f for f in day.flows.values() if f.reference == data["reference"]
                     and f.direction == "out"), None)
        if flow is None or flow.status != "open":
            event.done = True
            return
        amount = flow.remaining
        queued = [i for i in day.instructions if i.reference == flow.reference]
        if queued:
            ready = [i for i in queued if i.status in ("checked", "released")]
            if not ready:  # the bank's queue is waiting for an answer
                event.due_at = now + RETRY
                return
            amount = ready[-1].amount
        event.done = True
        if self._real_balance(day, flow.account_id, data["account"], now) < amount:
            flow.status = "failed"
            day.save_events([NormalEvent(
                "payment queue", f"SIM-{event.id}", "payment_failed", now,
                {"reference": flow.reference, "amount": str(amount), "reason": "not enough cash"})])
            return
        paid = cash(data["account"], "out", str(amount), flow.reference, data["party"])
        if self._account_is_dark(day, data["account"]):
            self.add(now, "cash", flow.reference, paid)  # paid, but we cannot see it yet
        else:
            self._send_cash(day, f"SIM-{event.id}", paid, now)

    def _real_balance(self, day: Day, account_id: int, code: str, now: datetime) -> Decimal:
        """The bank knows about cash that CLEM cannot see while a feed is silent."""
        unseen = sum((Decimal(e.payload["amount"]) * (1 if e.payload["direction"] == "in" else -1)
                      for e in self.plan
                      if e.kind == "cash" and not e.done and e.due_at <= now
                      and e.payload["account"] == code), Decimal(0))
        return day.balance(account_id) + unseen
