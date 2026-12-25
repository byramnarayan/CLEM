"""
File:    app/api/v1/proof/services/agent_picture.py
Feature: Proof (9)
Purpose: Builds a small made-up day in memory for one test case. It never touches the live cases or
         the database.
Moved:   from app/proof/agent/picture.py. Only the imports changed.
"""
from datetime import timedelta
from decimal import Decimal

import numpy as np

from app.api.v1.agent.services.tools.snapshot import Snapshot
from app.api.v1.decision.services.advice_rules import decide
from app.api.v1.decision.services.inputs import amount_inputs, funding_inputs
from app.api.v1.facts.services.readers.event_store import KnownEntries
from app.api.v1.proof.services.agent_cases import AgentCase
from app.api.v1.simulator.services.bank_data import ACCOUNTS, FEEDS, PARTIES, past_delays
from app.core.clock import at_local, local_today
from app.core.settings_store import CATALOGUE
from app.models import (
    Account,
    BankMessage,
    Case,
    Counterparty,
    DecisionCard,
    ExpectedFlow,
    Feed,
    PaymentInstruction,
)
from app.reference_cache import Reference
from app.worker.day import Day

NOW = "13:30"


class PictureDay(Day):
    """A day with the same questions and answers as the real one, but filled by hand."""

    def __init__(self, reference: Reference, feeds: list[Feed], flows: list[ExpectedFlow],
                 instructions: list[PaymentInstruction]) -> None:
        today = local_today()
        self.session, self.now, self.start = None, at_local(today, NOW), at_local(today, "00:00")
        self.reference = reference
        self.settings = {key: info.default for key, info in CATALOGUE.items()}
        self.feeds = {f.id: f for f in feeds}
        self.flows = {f.id: f for f in flows}
        self.instructions = instructions
        self.movements, self.matches, self.failures, self.proposals = [], [], [], []
        self.results, self.case_payments = {}, []
        self.cases, self.cards, self.forecasts, self.held = {}, {}, {}, {}
        self.statements, self.waiting_rows, self.entries = [], [], KnownEntries()
        self.live, self.carried, self.account_days, self.first_days, self.last_files = False, set(), {}, {}, {}


def _reference() -> tuple[Reference, dict[str, int]]:
    feed_ids = {code: number for number, (code, _, _) in enumerate(FEEDS, start=1)}
    accounts = {n: Account(id=n, code=code, name=name, correspondent=bank, currency="USD",
                           opening_balance=Decimal(5_000_000), has_unscheduled=False, feed_id=feed_ids[feed])
                for n, (code, name, bank, _, _, feed) in enumerate(ACCOUNTS, start=1)}
    parties = {n: Counterparty(id=n, name=p.name, group_name=p.group, clearing_agent=p.agent,
                               tolerance_minutes=p.tolerance) for n, p in enumerate(PARTIES, start=1)}
    random = np.random.default_rng(11)
    delays = {n: past_delays(p, random) for n, p in enumerate(PARTIES, start=1)}
    return Reference({}, accounts, parties, delays, {}), {p.name: n for n, p in parties.items()}


def _flow(number: int, reference: str, party_id: int, direction: str, amount: int, clock: str,
          hard: bool = False, settled: int = 0) -> ExpectedFlow:
    return ExpectedFlow(id=number, reference=reference, account_id=1, counterparty_id=party_id, direction=direction,
                        kind="FX settlement", amount=Decimal(amount), due_at=at_local(local_today(), clock),
                        hard_deadline=hard, late_charge=None, settled_amount=Decimal(settled), status="open")


def build(test: AgentCase) -> Snapshot:
    reference, party = _reference()
    main_id = party[test.bank]
    flows = [_flow(3, "RCV-88210", main_id, "in", 6_000_000, "13:00", settled=test.arrived),
             _flow(4, "PAY-4471", party["Continental Clearing"], "out", 8_000_000, "14:30", hard=True)]
    on_time = _flow(5, "RCV-10221", party["Aldgate Bank"], "in", 1_500_000, "09:30", settled=1_500_000)
    on_time.status, on_time.settled_at = "settled", at_local(local_today(), "09:34")
    flows.append(on_time)
    flows += [_flow(10 + n, f"RCV-{7000 + n}", party[name], "in", 400_000, "12:15")
              for n, name in enumerate(test.also_late)]
    feeds = [Feed(id=n, code=code, name=name, limit_minutes=limit, state="healthy",
                  last_heartbeat=at_local(local_today(), NOW)) for n, (code, name, limit) in enumerate(FEEDS, start=1)]
    for feed in feeds:
        if feed.code == test.silent_feed:
            feed.state, feed.last_heartbeat = "silent", at_local(local_today(), "12:40")
    queue = []
    if test.pays:
        if test.planned:
            flows.append(_flow(6, "INT-2207", party["Lender Group Agent"], "out", 7_800_000, "16:00"))
        queue.append(PaymentInstruction(
            id=1, account_id=1, counterparty_id=party["Lender Group Agent"], amount=Decimal(test.pays),
            reference="INT-2207", release_at=at_local(local_today(), "16:00"), status="new", hard_deadline=False,
            expected_id=6 if test.planned else None))
    day = PictureDay(reference, feeds, flows, queue)
    case = _case(test, day)
    day.cases[case.key] = case
    inputs = amount_inputs(day, queue[0], day.now) if queue else funding_inputs(day, 1, day.now)
    result = decide(inputs)
    card = DecisionCard(case_id=1, version=1, made_at=day.now, advice=result["advice"], headline=result["headline"],
                        option=result["option"], amount=Decimal(str(result["amount"])), decide_by=None,
                        probability=None, inputs=inputs, result=result)
    return Snapshot(day, case, card, _messages(test, main_id, party, day))


def _case(test: AgentCase, day: PictureDay) -> Case:
    title = "Payment INT-2207 does not match its plan" if test.pays else f"Money from {test.bank} is late"
    return Case(id=1, key=f"test:{test.key}", type="wrong_amount" if test.pays else "late_receipt", title=title,
                step="investigating", account_id=1, expected_id=None if test.pays else 3,
                instruction_id=1 if test.pays else None, critical=True, opened_at=day.now - timedelta(minutes=15))


def _messages(test: AgentCase, main_id: int, party: dict[str, int], day: PictureDay) -> list[BankMessage]:
    if not test.message:
        return []
    other = test.key == "trap_other_bank"
    return [BankMessage(id=1, event_id=50, counterparty_id=party["Aldgate Bank"] if other else main_id,
                        text=test.message, received_at=day.now - timedelta(minutes=5), category=test.topic,
                        category_by="test")]
