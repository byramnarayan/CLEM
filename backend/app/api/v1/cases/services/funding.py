"""
File:    app/api/v1/cases/services/funding.py
Feature: Case handling (5)
Purpose: After approval: what CLEM now expects to happen. CLEM does not move money. The bank does.
Moved:   from app/cases/actions/funding.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.api.v1.cases.services.history import SYSTEM, record
from app.api.v1.simulator.services.approved import bank_answers_delay, bank_answers_funding
from app.core.clock import minutes, show_time
from app.core.money import money
from app.models import Case, ExpectedFlow, Proposal
from app.worker.day import Day, funding_reference


def start_funding(day: Day, case: Case, proposal: Proposal) -> None:
    """A single option is one step. A combined plan is several steps with one approval."""
    if proposal.option != "plan":
        source = day.cards[case.id].inputs["spare_cash"]["account_id"] if proposal.option == "own_cash" else None
        proposal.funding_reference = _expect_cash(day, case, proposal.amount, source)
        return
    started = []
    for part in proposal.parts:
        if part["kind"] == "delay":
            _delay(day, case, part)
            started.append(part)
        else:
            reference = _expect_cash(day, case, money(part["amount"]), part.get("account_id"))
            started.append({**part, "reference": reference})
    proposal.parts = started  # now each step also knows which bank record will prove it


def _expect_cash(day: Day, case: Case, amount: Decimal, source_id: int | None) -> str:
    prefix = funding_reference(case.id, "")
    earlier = sum(f.reference.startswith(prefix) and f.direction == "in" for f in day.flows.values())
    reference = funding_reference(case.id, earlier + 1)
    due = day.now + minutes(day.setting("move_minutes" if source_id and day.planner_on else "funding_minutes"))
    account = day.reference.accounts[case.account_id]
    source = day.reference.accounts[source_id] if source_id else None
    party = day.reference.party_by_name["Our bank"]

    def flow(account_id: int, direction: str, name: str) -> None:
        day.add([ExpectedFlow(
            id=day.ids.next(ExpectedFlow), reference=name, account_id=account_id, counterparty_id=party.id,
            direction=direction, kind="funding", amount=amount, due_at=due, hard_deadline=False,
            late_charge=Decimal(0) if direction == "out" else None, settled_amount=Decimal(0),
            status="open")])

    flow(account.id, "in", reference)
    if source:
        flow(source.id, "out", f"{reference}-OUT")
    bank_answers_funding(day.session, due - timedelta(minutes=2), account.code,
                         source.code if source else None, amount, reference)
    return reference


def _delay(day: Day, case: Case, part: dict) -> None:
    """The payment stays in our plan for today, only later."""
    flow, before = day.flows[part["flow_id"]], day.flows[part["flow_id"]].due_at
    flow.due_at = datetime.fromisoformat(part["new_time"])
    day.add([])  # puts the payments back in time order
    bank_answers_delay(day.session, flow.reference, flow.due_at)
    record(day.session, case, "delayed", SYSTEM, day.now,
           f"{flow.reference} will now leave at {show_time(flow.due_at)}, not at {show_time(before)}.",
           [f"FL-{flow.id}"])
