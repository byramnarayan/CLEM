"""Everything the engine needs to know about today, loaded once and then kept up to date."""
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api.v1.cases.services.lifecycle import OPEN_STEPS
from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.event_ids import load_ids
from app.api.v1.facts.services.readers.event_store import save_events
from app.core.clock import at_local, zone
from app.core.database import read_together
from app.core.settings_store import current_settings, setting_values, value_or_default
from app.models import (
    AppState,
    Case,
    DecisionCard,
    Event,
    ExpectedFlow,
    Feed,
    Forecast,
    Match,
    Movement,
    Outcome,
    PaymentInstruction,
    Proposal,
)
from app.reference_cache import reference_cache

# Money in counts only when it is matched to something we expected, or is normal unscheduled cash.
USABLE_IN = ("matched", "unscheduled", "accepted")
BORROW_TODAY = "borrow_today"  # what the lender offers today, when that is less than our limit


def _all(statement: Select) -> Callable[[Session], list]:
    return lambda session: list(session.scalars(statement))


class Day:
    """
    Pass a session to change things. Without one, this is a read-only picture of the day.

    All tables are read at the same time, on their own connections. So make a Day before you
    change anything in the session, and use `add` for new rows.
    """

    def __init__(self, session: Session | None, now: datetime) -> None:
        self.session = session
        self.now = now
        self.start = at_local(now.astimezone(zone()).date(), "00:00")
        newest_card = select(DecisionCard).ext(distinct_on(DecisionCard.case_id)).order_by(
            DecisionCard.case_id, DecisionCard.version.desc())
        (self.reference, settings, feeds, flows, movements, instructions, cases, cards, proposals,
         forecasts, self.matches, self.failures, self.ids, self.known_messages, self.with_outcome,
         lender_limit) = read_together(
            reference_cache.get,
            current_settings,
            _all(select(Feed).order_by(Feed.id)),
            _all(select(ExpectedFlow).where(ExpectedFlow.due_at >= self.start).order_by(ExpectedFlow.due_at)),
            _all(select(Movement).where(Movement.booked_at >= self.start).order_by(Movement.booked_at, Movement.id)),
            _all(select(PaymentInstruction).where(PaymentInstruction.release_at >= self.start)
                 .order_by(PaymentInstruction.id)),
            _all(select(Case).order_by(Case.id)),
            _all(newest_card),
            _all(select(Proposal).where(Proposal.status.in_(("pending", "approved", "failed"))).order_by(Proposal.id)),
            _all(select(Forecast).where(Forecast.made_at >= self.start).order_by(Forecast.made_at)),
            _all(select(Match).where(Match.status == "confirmed").order_by(Match.id)),
            _all(select(Event).where(Event.type == "payment_failed").order_by(Event.id)),
            load_ids,
            lambda s: {(source, message) for source, message in s.execute(select(Event.source, Event.message_id))},
            lambda s: set(s.scalars(select(Outcome.case_id))),
            lambda s: s.scalar(select(AppState.value["limit"].astext).where(AppState.key == BORROW_TODAY)),
        )
        if session is not None:
            for rows in (feeds, flows, movements, instructions, cases, cards, proposals):
                session.add_all(rows)
        self.settings = setting_values(settings)
        if lender_limit is not None:  # the bank that lends to us offers less than our own limit today
            self.settings["borrow_limit"] = min(self.setting("borrow_limit"), Decimal(lender_limit))
        self.feeds: dict[int, Feed] = {f.id: f for f in feeds}
        self.flows: dict[int, ExpectedFlow] = {f.id: f for f in flows}
        self.movements: list[Movement] = movements
        self.instructions: list[PaymentInstruction] = instructions
        self.cases: dict[str, Case] = {c.key: c for c in cases}
        self.cards: dict[int, DecisionCard] = {c.case_id: c for c in cards}
        self.proposals: list[Proposal] = proposals
        self.forecasts: dict[int, Forecast] = {f.account_id: f for f in forecasts}

    def add(self, rows: Iterable[object]) -> None:
        """Save new rows and use them at once, without reading everything again."""
        rows = list(rows)
        self.session.add_all(rows)
        for row in rows:
            if isinstance(row, ExpectedFlow):
                self.flows[row.id] = row
            elif isinstance(row, Movement):
                self.movements.append(row)
            elif isinstance(row, PaymentInstruction):
                self.instructions.append(row)
            elif isinstance(row, Match):
                self.matches.append(row)
            elif isinstance(row, Event):
                self.failures.append(row)
        self.flows = dict(sorted(self.flows.items(), key=lambda item: (item[1].due_at, item[0])))
        self.movements.sort(key=lambda m: (m.booked_at, m.id))

    def save_events(self, events: list[NormalEvent]) -> int:
        """Keep new bank events. Returns how many were new."""
        facts = save_events(self.session, self.reference, self.ids, self.known_messages, events, self.now)
        self.add(facts)
        return len(facts)

    # --- simple questions about today ---

    def setting(self, key: str) -> Decimal:
        return value_or_default(self.settings, key)

    def open_cases(self) -> Iterable[Case]:
        return [c for c in self.cases.values() if c.step in OPEN_STEPS]

    def feed_ok(self, account_id: int) -> bool:
        return self.feeds[self.reference.accounts[account_id].feed_id].state == "healthy"

    def feed_silent_at(self, account_id: int) -> datetime:
        feed = self.feeds[self.reference.accounts[account_id].feed_id]
        return feed.last_heartbeat + timedelta(minutes=feed.limit_minutes)

    def balance(self, account_id: int) -> Decimal:
        """Confirmed balance. Duplicates and unmatched credits are not counted as cash we can use."""
        total = self.reference.accounts[account_id].opening_balance
        for m in self.movements:
            if m.account_id != account_id:
                continue
            if m.direction == "out":
                total -= m.amount
            elif m.status in USABLE_IN:
                total += m.amount
        return total

    def open_flows(self, account_id: int, direction: str) -> list[ExpectedFlow]:
        return [f for f in self.flows.values()
                if f.account_id == account_id and f.direction == direction and f.status == "open"]

    def pending_proposal(self, case: Case) -> Proposal | None:
        return next((p for p in reversed(self.proposals)
                     if p.case_id == case.id and p.status == "pending"), None)

    def approved_proposal(self, case: Case) -> Proposal | None:
        return next((p for p in reversed(self.proposals)
                     if p.case_id == case.id and p.status == "approved"), None)

    def failed_proposals(self, case: Case) -> list[Proposal]:
        return [p for p in self.proposals if p.case_id == case.id and p.status == "failed"]

    def funding_for(self, case: Case) -> list[ExpectedFlow]:
        """Every step that brings approved cash to this case. A combined plan can have several."""
        prefix = funding_reference(case.id, "")
        return [f for f in self.flows.values() if f.direction == "in" and f.reference.startswith(prefix)]

    def open_funding(self, case: Case) -> list[ExpectedFlow]:
        return [f for f in self.funding_for(case) if f.status == "open"]


def funding_reference(case_id: int, number: int | str) -> str:
    return f"CLEM-{case_id}-FUND-{number}"
