"""Everything the engine needs to know about today, loaded once and then kept up to date."""
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api.v1.cases.services.lifecycle import OPEN_STEPS
from app.api.v1.facts.services.entry_check import (
    COUNTS_TODAY,
    HELD_REVERSAL,
    HELD_UNKNOWN_BANK,
    HELD_VALUE_DATE,
    business_date,
)
from app.api.v1.facts.services.held_entries import (
    HELD,
    NOT_COUNTED,
    REVERSAL,
    HeldEntry,
    change_status,
    held_debits,
    read_held,
)
from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.event_ids import load_ids
from app.api.v1.facts.services.readers.event_store import counted_status, read_known, save_events
from app.api.v1.facts.services.waiting_rows import MissingRows, missing_rows, read_waiting
from app.core.clock import at_local, zone
from app.core.database import read_together
from app.core.kind import is_live
from app.core.money import show_money
from app.core.settings_store import PLANNER, current_settings, setting_values, value_or_default
from app.models import (
    AppState,
    Case,
    CasePayment,
    DecisionCard,
    Event,
    ExpectedFlow,
    Feed,
    Forecast,
    Match,
    Movement,
    Outcome,
    PaymentInstruction,
    Plan,
    PlanCase,
    Proposal,
    ProposalResult,
    Statement,
    User,
)
from app.models.reference import LOADED, MADE_UP
from app.reference_cache import REAL, reference_cache
from app.worker import live_day

MIXED = "mixed"

# Money in counts only when it is matched to something we expected, or is normal unscheduled cash.
USABLE_IN = ("matched", "unscheduled", "accepted")
# The bank has booked these. We do not use them yet.
BOOKED_BUT_HELD = (HELD_VALUE_DATE, HELD_REVERSAL, HELD_UNKNOWN_BANK)
# The results that end a decision, the strongest first, and the word that people see.
ENDED = {"failed": "failed", "out_of_date": "stale", "replaced": "replaced"}
LONGEST_CLOSED = timedelta(days=4)  # a business day is never before its date, so this is more than enough
BORROW_TODAY = "borrow_today"  # what the lender offers today, when that is less than our limit


def signed(m: Movement) -> Decimal:
    return m.amount if m.direction == "in" else -m.amount


def _in_order(m: Movement) -> tuple:
    return m.seen_at, m.id


def _all(statement: Select) -> Callable[[Session], list]:
    return lambda session: list(session.scalars(statement))


class Day:
    """
    Pass a session to change things. Without one, this is a read-only picture of the day.

    All tables are read at the same time, on their own connections. So make a Day before you
    change anything in the session, and use `add` for new rows.
    """

    def __init__(self, session: Session | None, now: datetime, look_at: Iterable[int] = ()) -> None:
        """`look_at` holds closed cases that a person looks at. In a live system their items are of earlier days."""
        self.session = session
        self.now = now
        self.live, looked = is_live(), set(look_at)
        self.was_off = False  # CLEM goes through a time in which it did not run
        self.start = at_local(now.astimezone(zone()).date(), "00:00")
        newest_card = select(DecisionCard).ext(distinct_on(DecisionCard.case_id)).order_by(
            DecisionCard.case_id, DecisionCard.version.desc())
        (self.reference, settings, feeds, flows, movements, instructions, cases, cards, proposals,
         forecasts, matches, self.failures, self.ids, self.known_messages, self.with_outcome,
         lender_limit, self.held, self.case_payments, results, self.entries,
         self.statements, planner, plans, plan_cases, self.waiting_rows, *live_parts) = read_together(
            reference_cache.get,
            current_settings,
            _all(select(Feed).order_by(Feed.id)),
            _all(live_day.flows_of(self.start, looked) if self.live else
                 select(ExpectedFlow).where(ExpectedFlow.due_at >= self.start)
                 .order_by(ExpectedFlow.due_at, ExpectedFlow.id)),
            _all(live_day.movements_of(self.start.astimezone(zone()).date() - LONGEST_CLOSED, looked) if self.live else
                 select(Movement).where(
                     Movement.counted_on >= self.start.astimezone(zone()).date() - LONGEST_CLOSED)),
            _all(live_day.instructions_of(self.start, looked) if self.live else
                 select(PaymentInstruction).where(PaymentInstruction.release_at >= self.start)
                 .order_by(PaymentInstruction.id)),
            _all(select(Case).order_by(Case.id)),
            _all(newest_card),
            _all(select(Proposal).where(Proposal.status.in_(("pending", "approved", "failed"))).order_by(Proposal.id)),
            _all(select(Forecast).where(Forecast.made_at >= self.start).order_by(Forecast.made_at, Forecast.id)),
            _all(select(Match).where(Match.status.in_(("confirmed", "suggested"))).order_by(Match.id)),
            _all(select(Event).where(Event.type == "payment_failed").order_by(Event.id)),
            load_ids,
            lambda s: {(source, message) for source, message in s.execute(select(Event.source, Event.message_id))},
            lambda s: set(s.scalars(select(Outcome.case_id))),
            lambda s: s.scalar(select(AppState.value["limit"].astext).where(AppState.key == BORROW_TODAY)),
            read_held,  # entries that do not count. Only the list of held entries may show them
            _all(select(CasePayment).order_by(CasePayment.linked_at, CasePayment.id)),
            _all(select(ProposalResult).order_by(ProposalResult.id)),
            read_known,
            _all(select(Statement).order_by(Statement.id)),
            lambda s: s.scalar(select(AppState.value["on"].as_boolean()).where(AppState.key == PLANNER)),
            _all(select(Plan).ext(distinct_on(Plan.account_id)).order_by(Plan.account_id, Plan.version.desc())),
            lambda s: list(s.execute(select(PlanCase.plan_id, PlanCase.case_id))),
            read_waiting,  # rows with a mistake. They can never count, but the account must say that they are missing
            *((live_day.open_days(), live_day.first_days, live_day.last_files) if self.live else ()),
        )
        self.account_days, self.first_days, self.last_files = live_parts or ({}, {}, {})
        if self.live:
            flows = [f for f in flows if not self._later(f)]
            # What is not of today is in the opening balance already.
            self.carried = {m.id for m in movements if m.counted_on < self.today(m.account_id)}
        else:
            self.carried = set()
            movements = [m for m in movements if m.counted_on >= self.today(m.account_id)]
        movements = sorted(movements, key=_in_order)
        if session is not None:
            for rows in (feeds, flows, movements, [h.movement for h in self.held.values()], instructions, cases, cards,
                         proposals, self.case_payments, self.statements, self.account_days.values(),
                         [m for m in matches if m.status == "suggested"]):
                session.add_all(rows)
        self.results: dict[int, list[ProposalResult]] = {}
        for row in results:
            self.results.setdefault(row.proposal_id, []).append(row)
        self.matches: list[Match] = [m for m in matches if m.status == "confirmed"]
        self.suggestions: list[Match] = [m for m in matches if m.status == "suggested"]
        self.settings = setting_values(settings)
        if lender_limit is not None:  # the bank that lends to us offers less than our own limit today
            self.settings["borrow_limit"] = min(self.setting("borrow_limit"), Decimal(lender_limit))
        self.planner_on = bool(planner)  # fixed at the start of the day, so the rules never change in the middle of it
        self.plans: dict[int, Plan] = {p.account_id: p for p in plans}
        self.plan_cases: dict[int, set[int]] = {}
        for plan_id, case_id in plan_cases:
            self.plan_cases.setdefault(plan_id, set()).add(case_id)
        self.feeds: dict[int, Feed] = {f.id: f for f in feeds}
        self.flows: dict[int, ExpectedFlow] = {f.id: f for f in flows}
        self.movements: list[Movement] = movements
        self.instructions: list[PaymentInstruction] = instructions
        self.cases: dict[str, Case] = {c.key: c for c in cases}
        self.cards: dict[int, DecisionCard] = {c.case_id: c for c in cards}
        self.proposals: list[Proposal] = proposals
        self.forecasts: dict[int, Forecast] = {f.account_id: f for f in forecasts}

    def today(self, account_id: int) -> date:
        """The business day of this account, from its own calendar."""
        return business_date(self.reference.accounts[account_id], self.now)

    def _later(self, flow: ExpectedFlow) -> bool:
        """The plan of a live system can hold later days. They join when their day begins."""
        return self.live and self.day_of(flow) > self.today(flow.account_id)

    def day_of(self, flow: ExpectedFlow) -> date:
        """The business day on which this payment is due."""
        return business_date(self.reference.accounts[flow.account_id], flow.due_at)

    def planned_before(self) -> set[str]:
        """The references of other days. A reference names one payment, for ever."""
        return set(read_together(lambda s: s.scalars(select(ExpectedFlow.reference)).all())[0]) if self.live else set()

    def opening(self, account_id: int) -> Decimal:
        """In a live system every day has its own opening balance. The one of the account was only the first."""
        found = self.account_days.get(account_id)
        return found.opening if found else self.reference.accounts[account_id].opening_balance

    def not_in_opening(self, m: Movement) -> bool:
        """An entry of an earlier day that came late. When CLEM worked out the opening balance itself, it knows that
        this entry is not in it. For an opening balance that the bank or a person gave, only a person can know."""
        first = self.first_days.get(m.account_id)
        return first is not None and m.booking_date is not None and m.booking_date >= first

    def opening_problem(self, account_id: int) -> str | None:
        """The bank gives another opening balance than CLEM, and the senior did not answer yet."""
        found = self.account_days.get(account_id)
        if found is None or found.state != "differs":
            return None
        currency = self.reference.accounts[account_id].currency
        return f"The bank opens with {show_money(found.bank_figure, currency)}, but CLEM worked out " \
               f"{show_money(found.opening, currency)}."

    def file_today(self, account_id: int) -> bool:
        last = self.last_files.get(account_id)
        return last is not None and business_date(self.reference.accounts[account_id], last) == self.today(account_id)

    def file_late(self, account_id: int) -> bool:
        """The file of today had to be here by now. Before the account is open today, nothing is late."""
        account = self.reference.accounts[account_id]
        if not self.live or not account.file_due_by or self.file_today(account_id):
            return False
        zone_name = account.calendar.time_zone if account.calendar and account.calendar.time_zone else None
        local = self.now.astimezone(ZoneInfo(zone_name) if zone_name else zone())
        return local.date() == self.today(account_id) and local.strftime("%H:%M") >= account.file_due_by

    def reference_changed(self) -> None:
        """Accounts, banks or history changed in this step, so the rest of the step must use the new ones."""
        self.session.flush()
        reference_cache.changed(self.session)
        self.reference = reference_cache.get(self.session)
        for feed in self.session.scalars(select(Feed).order_by(Feed.id)):
            self.feeds.setdefault(feed.id, feed)

    def add(self, rows: Iterable[object]) -> None:
        """Save new rows and use them at once, without reading everything again."""
        rows = list(rows)
        self.session.add_all(rows)
        for row in rows:
            if isinstance(row, ExpectedFlow):
                if not self._later(row):
                    self.flows[row.id] = row
            elif isinstance(row, Movement):
                self.movements.append(row)
            elif isinstance(row, PaymentInstruction):
                self.instructions.append(row)
            elif isinstance(row, Match):
                (self.suggestions if row.status == "suggested" else self.matches).append(row)
            elif isinstance(row, Event) and row.type == "payment_failed":
                self.failures.append(row)
        self.flows = dict(sorted(self.flows.items(), key=lambda item: (item[1].due_at, item[0])))
        self.movements.sort(key=_in_order)

    def save_events(self, events: list[NormalEvent], file_id: int | None = None) -> int:
        """Keep new bank events. Returns how many were new. Entries that are held do not join today's movements."""
        facts = save_events(self.session, self.reference, self.ids, self.known_messages, events, self.now, self.held,
                            self.entries, file_id)
        waiting = {h.movement.id for h in self.held.values()}
        self.session.add_all(f for f in facts if isinstance(f, Movement) and f.id in waiting)
        self.add(f for f in facts if not (isinstance(f, Movement) and f.id in waiting))
        return len(facts)

    def count_held(self, entry: HeldEntry, by: str, reason: str, status: str | None = None) -> None:
        """A held entry counts from now on."""
        movement = entry.movement
        account = self.reference.accounts[movement.account_id]
        self.stop_holding(entry, status or counted_status(entry.payload, account, movement), by, reason)
        movement.date_state, movement.counted_on = COUNTS_TODAY, self.today(movement.account_id)
        self.add([movement])

    def stop_holding(self, entry: HeldEntry, status: str, by: str, reason: str) -> None:
        self.set_status(entry.movement, status, by, reason)
        self.held = {key: h for key, h in self.held.items() if h is not entry}

    def set_status(self, movement: Movement, status: str, by: str, reason: str) -> None:
        change_status(self.session, movement, status, by, self.now, reason)
        if seen := self.entries.of(movement.id):
            seen.status = status

    def leave_out(self, movement: Movement, by: str, reason: str) -> None:
        """This entry of today is not part of any figure any more."""
        self.set_status(movement, NOT_COUNTED, by, reason)
        movement.counted_on = None
        self.movements = [m for m in self.movements if m is not movement]

    def hold(self, movement: Movement, state: str, reason: str) -> None:
        """An entry that passed the date check, but a person must look at it before it counts."""
        self.set_status(movement, HELD, "CLEM", reason)
        movement.date_state, movement.counted_on = state, None
        if seen := self.entries.of(movement.id):
            seen.date_state = state
        self.movements = [m for m in self.movements if m is not movement]
        self.held[movement.id] = HeldEntry(movement, seen.source if seen else "", {})

    def held_entry(self, movement_id: int | None) -> HeldEntry | None:
        return next((h for h in self.held.values() if h.movement.id == movement_id), None)

    def movement(self, movement_id: int | None) -> Movement | None:
        """A movement of today, or a held one."""
        entry = self.held_entry(movement_id)
        return entry.movement if entry else next((m for m in self.movements if m.id == movement_id), None)

    def held_debits(self, account_id: int) -> dict[str, Decimal]:
        return held_debits([h for h in self.held.values() if h.movement.account_id == account_id],
                           self.today(account_id))

    # --- matching ---

    def payable(self) -> list[ExpectedFlow]:
        """What an entry can pay. Paid ones are needed to find duplicates, and a loan can come after it failed."""
        return [f for f in self.flows.values() if f.status in ("open", "settled")
                or f.status == "failed" and f.kind == "funding"]

    def paid(self) -> dict[int, list[Decimal]]:
        """The credits that each expected flow already got."""
        amounts, found = {m.id: m.amount for m in self.movements}, {}
        for link in self.matches:
            found.setdefault(link.expected_id, []).append(amounts.get(link.movement_id, link.amount))
        return found

    def unexplained(self) -> list[Movement]:
        """Credits that fitted nothing, and that nobody has answered yet."""
        asked = {c.movement_id for c in self.open_cases() if c.key.startswith("unexpected:")}
        return [m for m in self.movements if m.status == "unexpected" and m.direction == "in" and m.id in asked]

    def suggestions_for(self, movement_id: int) -> list[Match]:
        return [m for m in self.suggestions if m.movement_id == movement_id]

    def end_suggestion(self, match: Match, status: str = "rejected") -> None:
        match.status = status
        self.suggestions = [m for m in self.suggestions if m is not match]
        if status == "confirmed":
            self.matches.append(match)

    # --- simple questions about today ---

    def setting(self, key: str) -> Decimal:
        return value_or_default(self.settings, key)

    def open_cases(self) -> Iterable[Case]:
        return [c for c in self.cases.values() if c.step in OPEN_STEPS]

    def owner_for(self, role: str) -> User:
        """The person of this role with the fewest open cases."""
        work = Counter(c.owner_id for c in self.open_cases())
        return min(self.reference.people_with(role), key=lambda u: (work[u.id], u.id))

    def feed_ok(self, account_id: int) -> bool:
        return self.feeds[self.reference.accounts[account_id].feed_id].state == "healthy"

    def feed_silent_at(self, account_id: int) -> datetime:
        feed = self.feeds[self.reference.accounts[account_id].feed_id]
        return feed.last_heartbeat + timedelta(minutes=feed.limit_minutes)

    def balance(self, account_id: int) -> Decimal:
        """Confirmed balance. Duplicates and unmatched credits are not counted as cash we can use."""
        total = self.opening(account_id)
        for m in self.movements:
            if m.account_id == account_id:
                total += self.usable(m) - (signed(m) if m.id in self.carried else 0)
        return total

    def book(self, account_id: int) -> Decimal:
        """What the bank should have: the opening balance and every entry of today, also the ones under review."""
        return self.opening(account_id) + sum((signed(m) for m in self.movements if m.account_id == account_id
                                               and m.id not in self.carried), Decimal(0))

    def usable(self, m: Movement) -> Decimal:
        """What this movement adds to the cash we can use. Money out is a minus."""
        if not self.counts(m):
            return Decimal(0)
        amount = m.amount - (m.excess_amount or 0)
        return amount if m.direction == "in" else -amount

    def excess_left(self, m: Movement) -> Decimal:
        """The part under review that the bank did not take back yet."""
        return (m.excess_amount or Decimal(0)) - sum((o.excess_amount or 0 for o in self.movements
                                                      if o.reverses_id == m.id), Decimal(0))

    def counts(self, m: Movement) -> bool:
        """Does this movement of today change the cash we can use?"""
        if m.status == NOT_COUNTED:
            return False
        if m.status == REVERSAL:  # taking back money that never counted must not lower the balance
            if first := next((o for o in self.movements if o.id == m.reverses_id), None):
                return self.counts(first)
            waiting = self.held_entry(m.reverses_id)
            # Money of an earlier day may be in the opening balance, so taking it back lowers the cash of today.
            return waiting is None or self.is_earlier_day(waiting.movement)
        return m.direction == "out" or m.status in USABLE_IN

    def is_earlier_day(self, m: Movement) -> bool:
        return m.booking_date is not None and m.booking_date < self.today(m.account_id)

    def figures(self, account_id: int) -> dict[str, Decimal]:
        """The three figures that are never mixed. Always: bank balance = usable + under review - held debits."""
        today, review, debits = self.today(account_id), Decimal(0), Decimal(0)
        for m in self.movements:
            if m.account_id == account_id:
                review += signed(m) - self.usable(m)
        for m in (h.movement for h in self.held.values()):
            if m.account_id == account_id and m.date_state in BOOKED_BUT_HELD \
                    and (m.booking_date == today or self.not_in_opening(m)):
                review += m.amount if m.direction == "in" else 0
                debits += m.amount if m.direction == "out" else 0
        usable = self.balance(account_id)
        return {"bank_balance": usable + review - debits, "usable": usable, "under_review": review,
                "held_debits": debits,
                "committed": sum((f.remaining for f in self.open_flows(account_id, "in") if f.kind == "funding"),
                                 Decimal(0))}

    def missing_rows(self, account_id: int) -> MissingRows:
        """How many rows of this account wait in quarantine. While there are some, its data is not complete."""
        return missing_rows(self.waiting_rows, self.reference.accounts[account_id].code)

    def old_opening(self, account_id: int) -> date | None:
        """The date of an opening balance that is not of today. Then the balance leaves out the days in between."""
        if account_id in self.account_days:
            return None
        dated = self.reference.accounts[account_id].opening_balance_date
        return dated if dated and dated != self.today(account_id) else None

    def data_origin(self, account_id: int) -> str:
        """Real, made-up, or mixed when the simulated bank and your own files both moved money on this account."""
        found = {LOADED if self.reference.accounts[account_id].source == LOADED else MADE_UP}
        found |= {MADE_UP if row.message.startswith("SIM-") else LOADED for row in self.entries.rows
                  if row.account_id == account_id}
        return MIXED if len(found) > 1 else REAL if LOADED in found else MADE_UP

    def statement_result(self, account_id: int) -> Statement | None:
        """The newest statement that could be checked. One without a result does not clear an earlier failure."""
        return next((s for s in reversed(self.statements) if s.account_id == account_id and s.state != "not_checked"),
                    None)

    def statement_failed(self, account_id: int) -> Statement | None:
        found = self.statement_result(account_id)
        return found if found and found.state == "failed" and not found.answered_by else None

    def open_flows(self, account_id: int, direction: str) -> list[ExpectedFlow]:
        return [f for f in self.flows.values()
                if f.account_id == account_id and f.direction == direction and f.status == "open"]

    def pending_proposal(self, case: Case) -> Proposal | None:
        return next((p for p in reversed(self.proposals)
                     if p.case_id == case.id and p.status == "pending"), None)

    def status_of(self, proposal: Proposal) -> str:
        """An approved row never changes. Its results say if it still stands: approved, failed, stale or replaced."""
        if proposal.status != "approved":
            return proposal.status
        results = {r.result for r in self.results.get(proposal.id, [])}
        return next((word for result, word in ENDED.items() if result in results), "approved")

    def add_result(self, proposal: Proposal, result: str, by: str, reason: str, funding: ExpectedFlow | None = None,
                   contact: str | None = None) -> None:
        row = ProposalResult(proposal_id=proposal.id, funding_id=funding.id if funding else None, result=result, by=by,
                             reason=reason, contact=contact, at=self.now)
        self.session.add(row)
        self.results.setdefault(proposal.id, []).append(row)

    def live_decisions(self, case: Case, payment_id: int | None = None) -> list[Proposal]:
        """Approved, and still standing. A case can have one for each payment, and more when a gap grows."""
        return [p for p in self.proposals if p.case_id == case.id and self.status_of(p) == "approved"
                and payment_id in (None, p.payment_id)]

    def approved_proposal(self, case: Case, payment_id: int | None = None) -> Proposal | None:
        return next(reversed(self.live_decisions(case, payment_id)), None)

    def approved_today(self, user_id: int | None = None) -> list[Proposal]:
        """What people approved today and what still stands. A loan that failed does not count any more."""
        return [p for p in self.proposals if self.status_of(p) == "approved" and p.decided_at
                and p.decided_at >= self.start and user_id in (None, p.decided_by_id)]

    def borrowed_today(self) -> Decimal:
        """Loans that were approved today, alone or as a part of a plan."""
        loans = [Decimal(str(part["amount"])) for p in self.approved_today() for part in p.parts or []
                 if part["kind"] == "borrow"]
        return sum(loans, Decimal(0)) + sum((p.amount for p in self.approved_today() if p.option == "borrow"),
                                            Decimal(0))

    def current_decision(self, case: Case) -> Proposal | None:
        """The decision that the case now follows. None when its card shows a gap that nobody decided on."""
        card = self.cards.get(case.id)
        if card and card.inputs["kind"] == "funding" and card.result["shortfall"] > 0:
            last = self.approved_proposal(case, card.inputs["payment"]["id"])
            return last if last and last.option == "wait" else None
        return self.approved_proposal(case)

    def failed_proposals(self, case: Case, payment_id: int | None = None) -> list[Proposal]:
        return [p for p in self.proposals if p.case_id == case.id and self.status_of(p) == "failed"
                and payment_id in (None, p.payment_id)]

    def payments_of(self, case: Case) -> list[CasePayment]:
        """Every payment that was short of cash in this case, in the order that people saw them."""
        return [link for link in self.case_payments if link.case_id == case.id]

    def proposal_of(self, funding: ExpectedFlow) -> Proposal | None:
        return next((p for p in self.proposals if funding.reference in funding_references(p)), None)

    def not_confirmed(self, flow: ExpectedFlow) -> bool:
        """Approved money that no bank record shows, while we cannot say that it failed."""
        if flow.kind != "funding" or flow.direction != "in" or flow.status != "open":
            return False
        return not self.feed_ok(flow.account_id) or self._says_paid(flow)

    def _says_paid(self, flow: ExpectedFlow) -> bool:
        return any(r.funding_id == flow.id and r.result == "lender_says_paid"
                   for rows in self.results.values() for r in rows)

    def funding_for(self, case: Case) -> list[ExpectedFlow]:
        """Every step that brings approved cash to this case. A combined plan can have several."""
        prefix = funding_reference(case.id, "")
        return [f for f in self.flows.values() if f.direction == "in" and f.reference.startswith(prefix)]

    def open_funding(self, case: Case) -> list[ExpectedFlow]:
        return [f for f in self.funding_for(case) if f.status == "open"]


def funding_references(proposal: Proposal) -> set[str]:
    """The bank references that prove the money of this decision."""
    parts = {p["reference"] for p in proposal.parts or [] if "reference" in p}
    return parts | ({proposal.funding_reference} if proposal.funding_reference else set())


def funding_reference(case_id: int, number: int | str) -> str:
    return f"CLEM-{case_id}-FUND-{number}"
