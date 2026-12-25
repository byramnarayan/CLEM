"""
File:    app/api/v1/agent/services/tools/snapshot.py
Feature: AI agent (6)
Purpose: Everything the agent may look at, read once in a read-only transaction.
Moved:   from app/agent/tools/snapshot.py. Only the imports changed.
"""
from dataclasses import dataclass, field

from sqlalchemy import select

from app.api.v1.agent.services.masking import known_references
from app.api.v1.cases.services.common import find_case
from app.core.clock import show_time
from app.core.database import read_only_scope, read_together
from app.core.money import show_money
from app.models import BankMessage, Case, DecisionCard, ExpectedFlow, Feedback
from app.worker.day import Day
from app.worker.engine import read_clock

MOST_RECORDS = 25


@dataclass
class Snapshot:
    day: Day
    case: Case
    card: DecisionCard | None
    messages: list[BankMessage]
    good_examples: list[dict] = field(default_factory=list)
    references: list[str] = field(default_factory=list)  # hidden before anything goes to the AI service

    @property
    def flow(self) -> ExpectedFlow | None:
        case = self.case
        if case.instruction_id:
            item = next(i for i in self.day.instructions if i.id == case.instruction_id)
            return self.day.flows.get(item.expected_id) if item.expected_id else None
        return self.day.flows.get(case.expected_id) if case.expected_id else None

    @property
    def party_id(self) -> int | None:
        if self.flow:
            return self.flow.counterparty_id
        movement = self.day.movement(self.case.movement_id)
        return movement.counterparty_id if movement else None

    def party(self, party_id: int | None) -> str:
        return self.day.reference.parties[party_id].name if party_id else "unknown"

    def money(self, amount, account_id: int) -> str:
        return show_money(amount, self.day.reference.accounts[account_id].currency)


def take_snapshot(case_id: int) -> Snapshot:
    # The day is read before the transaction below opens. If the clock row were still locked by that
    # transaction, a reset waiting to truncate the tables would block the day's own reads, and nothing could end.
    day = Day(None, read_together(read_clock)[0]["now"])
    case = find_case(day, case_id)
    with read_only_scope() as session:
        messages = list(session.scalars(select(BankMessage).order_by(BankMessage.id.desc()).limit(20)))
        liked = session.scalars(select(Feedback).where(
            Feedback.kind == "explanation", Feedback.new_value == "useful").order_by(Feedback.id.desc()).limit(10))
        examples = [row.context["explanation"] for row in liked
                    if row.context.get("type") == case.type and row.context.get("explanation")]
        return Snapshot(day, case, day.cards.get(case.id), messages, examples[:2], known_references(session))


def flow_record(shot: Snapshot, flow: ExpectedFlow) -> dict:
    party = shot.day.reference.parties[flow.counterparty_id]
    late = (shot.day.now - flow.due_at).total_seconds() / 60
    return {
        "id": f"FL-{flow.id}", "reference": flow.reference, "bank": party.name,
        "clearing_agent": party.clearing_agent,
        "direction": "money in" if flow.direction == "in" else "money out", "kind": flow.kind,
        "amount": shot.money(flow.amount, flow.account_id),
        "arrived_so_far": shot.money(flow.settled_amount, flow.account_id),
        "still_missing": shot.money(flow.remaining, flow.account_id),
        "due": show_time(flow.due_at),
        "arrived_at": show_time(flow.settled_at) if flow.settled_at else None,
        "status": flow.status,
        "minutes_past_due": round(late) if flow.status == "open" and late > 0 else 0,
        "fixed_deadline": flow.hard_deadline,
    }
