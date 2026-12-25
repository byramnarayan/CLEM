"""
The engine. For one moment in time it reads new facts, updates cases, cards and clocks.

The order matters: match cash, check feeds, find problems, decide, then check the clocks.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.v1.cases.services.deadline_clock import check_clock, set_clock
from app.api.v1.cases.services.funding_check import check_funding
from app.api.v1.cases.services.history import SYSTEM, move_case, record
from app.api.v1.cases.services.lifecycle import ACCEPTING, ASSIGNED, DETECTED, INVESTIGATING, OWNER_ROLE, RESOLVING
from app.api.v1.cases.services.outcomes import save_outcome, settle_cases
from app.api.v1.cases.services.severity import is_critical
from app.api.v1.decision.services.advice_rules import decide
from app.api.v1.decision.services.cards import update_card
from app.api.v1.decision.services.inputs import amount_inputs, funding_inputs, is_late
from app.api.v1.decision.services.planner.saved_plans import case_inputs, save_plans
from app.api.v1.estimates.learning.services.features import case_features
from app.api.v1.estimates.learning.services.small_model import mark, probability
from app.api.v1.estimates.services.covariates import used
from app.api.v1.estimates.services.forecaster import (
    SLOT,
    make_forecast,
    slot_start,
    slots_done,
    sums_by_slot,
    usual_range,
)
from app.api.v1.facts.services.entry_check import (
    HELD_FUTURE,
    HELD_PRIOR_DAY,
    HELD_UNKNOWN_BANK,
    HELD_VALUE_DATE,
    WHY,
    business_date,
    is_reached,
)
from app.api.v1.facts.services.held_entries import HELD, HeldEntry, change_status
from app.api.v1.facts.services.matching.feed_monitor import check_feeds
from app.api.v1.facts.services.matching.matcher import Share, match_movements
from app.api.v1.facts.services.openings import compare_openings
from app.api.v1.facts.services.reversals import link_reversals
from app.api.v1.facts.services.same_payout import end_cancelled, find_twice
from app.core.clock import show_time
from app.core.money import show_money
from app.models import Case, ExpectedFlow, Forecast, Match, Movement, ReceiptHistory
from app.worker.day import Day

EXTRA_FUNDING = "extra_funding:"  # the start of the case key


class Pipeline:
    def __init__(self, session: Session, now: datetime, model_params: dict | None) -> None:
        self.session = session
        self.day = Day(session, now)
        self.model = model_params
        self.history_changed = False
        self.plans: dict[int, dict] = {}  # by account, while one plan for each account decides

    def step(self, now: datetime) -> None:
        self.day.now = now
        self._feeds(now)
        self._held(now)
        compare_openings(self)
        end_cancelled(self.day, now)
        find_twice(self, now)
        self._match(now)
        link_reversals(self, now)
        self._late_receipts(now)
        self._outgoing_amounts(now)
        self._unscheduled(now)
        check_funding(self.day, now)
        settle_cases(self.day, now)
        self._open_again(now)
        self._decide(now)
        for case in self.day.open_cases():
            check_clock(self.day, case, now)

    # --- facts ---

    def _feeds(self, now: datetime) -> None:
        for feed, state in check_feeds(list(self.day.feeds.values()), now):
            key = f"feed:{feed.id}:{feed.last_heartbeat:%Y%m%d%H%M}"
            if state == "silent":
                self.open_case(key, "feed_silent", f"{feed.name} has gone silent", now,
                               f"No signal since {show_time(feed.last_heartbeat)}. "
                               f"The limit is {feed.limit_minutes} minutes.",
                               [f"FD-{feed.id}"], feed_id=feed.id)
                continue
            for case in self.day.open_cases():
                if case.feed_id == feed.id and case.step != "accepting":
                    move_case(self.session, case, "accepting", SYSTEM, now,
                              f"{feed.name} is sending signals again. Missed messages were read in order.",
                              [f"FD-{feed.id}"])

    def _held(self, now: datetime) -> None:
        """Entries that were too early are checked again when the clock moves."""
        for entry in list(self.day.held.values()):
            m = entry.movement
            account = self.day.reference.accounts[m.account_id]
            today = business_date(account, now)
            if m.date_state == HELD_UNKNOWN_BANK:
                self._bank_known_now(entry, today, now)
            elif m.date_state == HELD_PRIOR_DAY and self.day.not_in_opening(m):
                self._came_a_day_late(entry, today, now)
            elif m.date_state == HELD_VALUE_DATE and m.value_date <= today and self.day.not_in_opening(m):
                self.day.count_held(entry, SYSTEM, "Its value date is here, and CLEM did not count it before.")
            elif m.date_state == HELD_FUTURE and is_reached(m.booked_at, m.booking_date, account, now):
                if self._unknown_bank(entry):
                    m.date_state = HELD_UNKNOWN_BANK
                    change_status(self.session, m, HELD, SYSTEM, now, WHY[HELD_UNKNOWN_BANK])
                elif m.value_date and m.value_date > today:
                    m.date_state = HELD_VALUE_DATE
                    change_status(self.session, m, HELD, SYSTEM, now, WHY[HELD_VALUE_DATE])
                else:
                    self.day.count_held(entry, SYSTEM, "The clock reached the booking date and time.")
            elif m.date_state == HELD_VALUE_DATE and m.value_date <= today:
                self.open_case(
                    f"held:{m.id}", "unusual_cash", f"{self._money(m)} was held until today and needs a check", now,
                    f"{m.reference} was booked on {m.booking_date} for use from {m.value_date}. It "
                    "may already be in the opening balance, so CLEM did not add it. A person must decide.",
                    [f"MV-{m.id}", f"EV-{m.event_id}"], account_id=m.account_id, movement_id=m.id)

    def _came_a_day_late(self, entry: HeldEntry, today: date, now: datetime) -> None:
        """Many banks send the statement of a day on the next morning. CLEM worked out the opening balance without this
        entry, so it counts today, once."""
        m = entry.movement
        if self._unknown_bank(entry):
            m.date_state = HELD_UNKNOWN_BANK
            change_status(self.session, m, HELD, SYSTEM, now, WHY[HELD_UNKNOWN_BANK])
        elif m.value_date and m.value_date > today:
            m.date_state = HELD_VALUE_DATE
            change_status(self.session, m, HELD, SYSTEM, now, WHY[HELD_VALUE_DATE])
        else:
            self.day.count_held(entry, SYSTEM, f"It is of {m.booking_date} and came late. CLEM worked out the opening "
                                               "balance without it, so it counts today.")

    def _unknown_bank(self, entry: HeldEntry) -> bool:
        name = entry.payload.get("counterparty")
        return bool(name) and entry.movement.counterparty_id is None and self.day.reference.party(name) is None \
            and not entry.movement.is_reversal

    def _bank_known_now(self, entry: HeldEntry, today: date, now: datetime) -> None:
        """A second person approved the bank or its other name, so the usual checks go on where they stopped."""
        m, party = entry.movement, self.day.reference.party(entry.payload.get("counterparty"))
        if party is None:
            return
        m.counterparty_id = party.id
        if m.booking_date and m.booking_date < today:
            m.date_state = HELD_PRIOR_DAY
            change_status(self.session, m, HELD, SYSTEM, now, WHY[HELD_PRIOR_DAY])
        else:
            self.day.count_held(entry, SYSTEM, f"CLEM now knows this bank: {party.name}.")

    def _match(self, now: datetime) -> None:
        day = self.day
        new = [m for m in day.movements if m.status == "new" and not m.is_reversal]
        if not new:
            return
        earlier = [m for m in day.movements if m.status == "matched"]
        for link in match_movements(new, day.payable(), earlier, day.setting("fee_limit"), day.paid(),
                                    day.unexplained()):
            movement, flow = link.movement, link.expected
            status = {"confirmed": "matched", "overpaid": "unexpected"}.get(link.status, link.status)
            if movement.status != status:  # one credit can have several suggestions
                change_status(self.session, movement, status, SYSTEM, now, link.rule)
            if flow is not None and link.status in ("confirmed", "suggested"):
                day.add([Match(expected_id=flow.id, movement_id=movement.id, rule=link.rule, rule_code=link.rule_code,
                               reason=link.reason, amount=link.share.applied, status=link.status)])
            if link.status == "confirmed":
                self.settle(flow, movement, link.share, link.repeats, now)
            elif link.status == "duplicate":
                self._came_twice(movement, movement.amount, now)
            elif link.status == "overpaid":
                self._overpaid(flow, movement, movement.amount, now)
            elif link.status == "unexpected":
                self.unexpected_cash(movement, now)

    def settle(self, flow: ExpectedFlow, movement: Movement, share: Share, repeats: bool, now: datetime) -> None:
        """The applied part pays the receipt. More than that stays under review, and a person gets a case."""
        late_loan = flow.kind == "funding" and flow.status == "failed"
        flow.charge_amount, movement.excess_amount = share.charge, share.excess
        self.receive(flow, movement, share.applied, now)
        if late_loan:
            self._extra_funding(flow, movement, now)
        if share.excess and repeats:
            self._came_twice(movement, share.excess, now)
        elif share.excess:
            self._overpaid(flow, movement, share.excess, now)
        for other in [m for m in self.day.suggestions if m.expected_id == flow.id and m.amount > flow.remaining]:
            self.day.end_suggestion(other)
            if self.day.suggestions_for(other.movement_id):
                continue
            left_over = self.day.movement(other.movement_id)
            if left_over and left_over.status == "suggested":
                change_status(self.session, left_over, "unexpected", SYSTEM, now, f"{flow.reference} was already paid.")
                self.unexpected_cash(left_over, now)

    def _came_twice(self, movement: Movement, amount: Decimal, now: datetime) -> None:
        money = show_money(amount, self._currency(movement.account_id))
        self.open_case(
            f"duplicate:{movement.id}", "duplicate",
            f"{'Credit' if movement.direction == 'in' else 'Payment'} of {money} came twice ({movement.reference})",
            now, f"The same reference and amount were already booked. {money} is not counted as cash we can use."
            if movement.direction == "in" else "The same payment left the account twice.",
            [f"MV-{movement.id}", f"EV-{movement.event_id}"],
            account_id=movement.account_id, movement_id=movement.id)

    def _overpaid(self, flow: ExpectedFlow, movement: Movement, excess: Decimal, now: datetime) -> None:
        money = show_money(excess, self._currency(movement.account_id))
        party = self.day.reference.parties[flow.counterparty_id].name
        self.open_case(
            f"overpaid:{movement.id}", "overpayment", f"{party} sent {money} more than expected ({flow.reference})",
            now, f"We expected {show_money(flow.amount, self._currency(flow.account_id))} for {flow.reference}. The "
            f"extra {money} is under review, and it is not counted as cash we can use. A person must decide.",
            [f"MV-{movement.id}", f"EV-{movement.event_id}", f"FL-{flow.id}"],
            account_id=movement.account_id, movement_id=movement.id)

    def _extra_funding(self, flow: ExpectedFlow, movement: Movement, now: datetime) -> None:
        """A loan that was already called failed came after all. It is real cash, and a person decides what to do."""
        proposal = self.day.proposal_of(flow)
        if proposal:
            self.day.add_result(proposal, "arrived_late", SYSTEM, "The bank record came after the funding failed.",
                                flow)
        self.open_case(
            f"{EXTRA_FUNDING}{flow.id}", "unusual_cash", f"Extra funding of {self._money(movement)} arrived late", now,
            f"{flow.reference} was called failed, and the money came after all. It is counted once in the balance. "
            "It may no longer be needed. CLEM does not send it back. A person must decide.",
            [f"MV-{movement.id}", f"EV-{movement.event_id}", f"FL-{flow.id}"], role=OWNER_ROLE["late_receipt"],
            account_id=movement.account_id, movement_id=movement.id)

    def unexpected_cash(self, movement: Movement, now: datetime) -> None:
        self.open_case(
            f"unexpected:{movement.id}", "unusual_cash",
            f"{self._money(movement)} {'arrived' if movement.direction == 'in' else 'left'} "
            "that nobody expected", now,
            "No expected cash fits this movement."
            + (" It is not counted as cash we can use." if movement.direction == "in" else ""),
            [f"MV-{movement.id}", f"EV-{movement.event_id}"],
            account_id=movement.account_id, movement_id=movement.id)

    def receive(self, flow: ExpectedFlow, movement: Movement, amount: Decimal, now: datetime) -> None:
        flow.settled_amount += amount
        if flow.remaining == 0 and flow.status != "settled":  # the missing part of a bank charge can still come later
            flow.status, flow.settled_at = "settled", movement.seen_at
            # A delay is only real when the bank gave a booking time.
            if flow.direction == "in" and flow.kind != "funding" and movement.booked_at:
                delay = round((movement.booked_at - flow.due_at).total_seconds() / 60)
                self.history_changed = True
                self.session.add(ReceiptHistory(
                    counterparty_id=flow.counterparty_id, due_at=flow.due_at, delay_minutes=delay,
                    amount=flow.amount, source="observed"))
        for case in self.day.open_cases():
            if case.type != "late_receipt" or case.expected_id != flow.id:
                continue
            left = "Nothing is missing now." if flow.remaining == 0 else \
                f"{show_money(flow.remaining, self._currency(flow.account_id))} is still missing."
            if flow.charge_amount:
                charge = show_money(flow.charge_amount, self._currency(flow.account_id))
                left = f"A bank charge of {charge} was taken off."
            record(self.session, case, "cash_arrived", SYSTEM, now,
                   f"{show_money(amount, self._currency(flow.account_id))} arrived for {flow.reference}. {left}",
                   [f"MV-{movement.id}", f"EV-{movement.event_id}"])

    # --- problems ---

    def _late_receipts(self, now: datetime) -> None:
        for flow in list(self.day.flows.values()):
            if flow.kind == "funding" or not is_late(self.day, flow, now):
                continue
            party = self.day.reference.parties[flow.counterparty_id]
            amount = show_money(flow.remaining, self._currency(flow.account_id))
            part = flow.settled_amount > 0
            key = self._late_key(flow, now)
            if key is None:
                continue
            self.open_case(
                key, "late_receipt",
                f"{amount} from {party.name} is {'short' if part else 'late'}", now,
                f"{flow.reference} was due at {show_time(flow.due_at)}. The {party.tolerance_minutes}-minute "
                f"limit has passed and {amount} has not arrived.",
                [f"FL-{flow.id}"], account_id=flow.account_id, expected_id=flow.id)

    def _late_key(self, flow: ExpectedFlow, now: datetime) -> str | None:
        """One case for each late receipt. If that case is closed, and the money is still missing
        when a different payment becomes short, the new problem gets its own case."""
        known = [c for c in self.day.cases.values()
                 if c.type == "late_receipt" and c.expected_id == flow.id]
        if not known:
            return f"late:{flow.id}"
        if known[-1].step != "closed":
            return None
        inputs = funding_inputs(self.day, flow.account_id, now)
        payment = inputs["payment"]
        followed = {p.payment_id for c in known for p in self.day.payments_of(c)}
        if payment is None or payment["id"] in followed:
            return None
        return f"late:{flow.id}:{payment['id']}" if decide(inputs)["shortfall"] > 0 else None

    def _outgoing_amounts(self, now: datetime) -> None:
        day = self.day
        for item in [i for i in day.instructions if i.status == "new"]:
            flow = next((f for f in day.flows.values()
                         if f.reference == item.reference and f.direction == "out"
                         and f.account_id == item.account_id and f.status == "open"), None)
            item.expected_id = flow.id if flow else None
            key = f"amount:{item.account_id}:{item.reference}"
            case = day.cases.get(key)
            if flow and flow.remaining == item.amount:
                item.status = "checked"
                if case and case.step != "closed":
                    record(self.session, case, "corrected", SYSTEM, now,
                           f"A corrected payment of {show_money(item.amount, self._currency(item.account_id))} "
                           "arrived. It matches the schedule.", [f"PI-{item.id}", f"EV-{item.event_id}"])
                    case.confirming_event_id = item.event_id
                    save_outcome(day, case, now, None, day.setting("hold_cost"),
                                 "The wrong amount was caught before release. A corrected payment came.")
                    if case.step != "accepting":
                        move_case(self.session, case, "accepting", SYSTEM, now,
                                  "The wrong payment was replaced before it was released.",
                                  [f"PI-{item.id}"])
                continue
            item.status = "flagged"
            amount = show_money(item.amount, self._currency(item.account_id))
            text = (f"The payment says {amount}, but the schedule says "
                    f"{show_money(flow.remaining, self._currency(item.account_id))}."
                    if flow else f"No expected payment was found for {item.reference}.")
            self.open_case(key, "wrong_amount", f"Payment of {amount} does not match its schedule", now,
                           text, [f"PI-{item.id}", f"EV-{item.event_id}"]
                           + ([f"FL-{flow.id}"] if flow else []),
                           role="senior" if item.hard_deadline else None,
                           account_id=item.account_id, instruction_id=item.id)

    def _unscheduled(self, now: datetime) -> None:
        day, done = self.day, slots_done(now)
        for account in day.reference.accounts.values():
            history = day.reference.unscheduled.get(account.id)
            if not history:
                continue
            last = day.forecasts.get(account.id)
            if last and slots_done(last.made_at) >= done:
                continue
            signed = [(m.seen_at, float(m.amount) * (1 if m.direction == "in" else -1))
                      for m in day.movements
                      if m.account_id == account.id and m.status == "unscheduled"]
            today = sums_by_slot(now, signed, done)
            marks = self._marks(account, now) if account.id in day.reference.with_covariates else None
            view = make_forecast(history, today, now, marks)
            slots = view.slots
            if not account.has_unscheduled:  # an unplanned credit needs a person here, so never plan with one
                slots = [{**s, **{k: min(s[k], 0.0) for k in ("low", "middle", "high")}} for s in slots]
            made = Forecast(account_id=account.id, made_at=now, model=view.model, slots=slots,
                            covariates=used(marks) if view.with_marks else None)
            self.session.add(made)
            day.forecasts[account.id] = made
            if done and day.feed_ok(account.id):
                self._unusual(account, history, today[-1], done - 1, now)

    def _marks(self, account, now: datetime) -> list[dict]:
        """What was known this morning about every past day, and about today."""
        today, reference = business_date(account, now), self.day.reference
        return [reference.knowledge.marks(account.calendar, on, today) for on in (*reference.dates[account.id], today)]

    def _unusual(self, account, history: list, actual: float, slot: int, now: datetime) -> None:
        low, high = usual_range(history, slot)
        payments = [f for f in self.day.open_flows(account.id, "out") if f.due_at >= now]
        if low <= actual <= high or not payments:
            return
        gap = low - actual if actual < low else actual - high
        # Only a movement large enough to matter to the next payment becomes a case.
        if gap < 0.1 * float(payments[0].remaining):
            return
        start = slot_start(now, slot)
        amount = show_money(abs(actual), account.currency)
        self.open_case(
            f"unusual:{account.id}:{start:%Y%m%d%H%M}", "unusual_cash",
            f"{amount} of unusual cash {'left' if actual < 0 else 'entered'} {account.name}", now,
            f"Between {show_time(start)} and {show_time(start + SLOT)} the usual range is "
            f"{show_money(low, account.currency)} to {show_money(high, account.currency)}.",
            [f"MV-{m.id}" for m in self.day.movements
             if m.account_id == account.id and m.status == "unscheduled"
             and start <= m.seen_at < start + SLOT][:10],
            account_id=account.id)

    def open_case(self, key: str, kind: str, title: str, now: datetime, text: str,
                  evidence: list[str], role: str | None = None, **links) -> Case | None:
        """One case for each problem. Returns nothing when it is already known."""
        if key in self.day.cases:
            return None
        owner = self.day.owner_for(role or OWNER_ROLE[kind])
        case = Case(id=self.day.ids.next(Case), key=key, type=kind, title=title[:200], step=DETECTED, owner_id=owner.id,
                    opened_at=now, features={}, critical=False, critical_by="rule",
                    priority=Decimal(0), reminded=False, escalated=False, **links)
        self.session.add(case)
        self.day.cases[key] = case
        record(self.session, case, DETECTED, SYSTEM, now, text, evidence)
        move_case(self.session, case, ASSIGNED, SYSTEM, now, f"{owner.name} owns this case.")
        return case

    # --- decisions ---

    def _open_again(self, now: datetime) -> None:
        """A case that waits to be closed opens again when the same missing money makes another payment short."""
        opened: set[int] = set()
        for case in self.day.open_cases():
            receipt = self.day.flows.get(case.expected_id) if case.expected_id else None
            if case.step != ACCEPTING or case.type != "late_receipt" or receipt is None or receipt.status != "open":
                continue
            inputs = funding_inputs(self.day, case.account_id, now)
            payment, result = inputs["payment"], decide(inputs)
            if payment is None or result["shortfall"] <= 0 or self._followed(payment["id"]) \
                    or payment["id"] in opened:
                continue
            opened.add(payment["id"])
            case.confirming_event_id = None
            move_case(self.session, case, RESOLVING, SYSTEM, now,
                      f"{payment['reference']} is now short of cash as well, so this case stays open.",
                      [f"FL-{payment['id']}"])

    def _followed(self, payment_id: int) -> bool:
        """Does an open case already work on this payment?"""
        working = {c.id for c in self.day.open_cases() if c.step != ACCEPTING}
        return any(p.payment_id == payment_id and p.case_id in working for p in self.day.case_payments)

    def _decide(self, now: datetime) -> None:
        if self.day.planner_on:
            self.plans = save_plans(self.day, now)
        for case in self.day.open_cases():
            if case.step == "accepting":
                continue
            inputs = self._inputs(case, now)
            if inputs is None:
                if not case.features:
                    self._score(case, None, None, now)
                if case.step == ASSIGNED and case.type != "feed_silent":
                    move_case(self.session, case, INVESTIGATING, SYSTEM, now, "Facts were collected.")
                set_clock(self.day, case, None, now)
                continue
            result = update_card(self.day, case, inputs, now)
            if case.step == ASSIGNED:
                move_case(self.session, case, INVESTIGATING, SYSTEM, now, "Facts were collected.")
            if case.step == INVESTIGATING:
                move_case(self.session, case, RESOLVING, SYSTEM, now, "A decision card is ready.")
            self._score(case, inputs, result, now)
            set_clock(self.day, case, result, now)
            if result.get("missing"):
                self._send_to_senior(case, result, now)

    def _send_to_senior(self, case: Case, result: dict, now: datetime) -> None:
        """No mix of sources is enough, so a person with more authority must take over now."""
        if case.escalated:
            return
        senior = self.day.owner_for("senior")
        case.escalated, case.owner_id = True, senior.id
        missing = show_money(result["missing"], self._currency(case.account_id))
        record(self.session, case, "escalated", SYSTEM, now,
               f"All sources together are {missing} short. {senior.name} now owns this case.",
               [f"CARD-{case.id}.{self.day.cards[case.id].version}"])

    def _inputs(self, case: Case, now: datetime) -> dict | None:
        if case.type == "wrong_amount":
            item = next(i for i in self.day.instructions if i.id == case.instruction_id)
            return amount_inputs(self.day, item, now)
        if case.key.startswith(EXTRA_FUNDING):
            return None  # it has no gap of its own. A person reviews it
        if case.type in ("late_receipt", "unusual_cash") and case.account_id:
            planned = self.plans.get(case.account_id)
            inputs = planned and case_inputs(planned) or funding_inputs(self.day, case.account_id, now)
            return inputs if inputs["payment"] or case.type == "late_receipt" else None
        return None

    def _score(self, case: Case, inputs: dict | None, result: dict | None, now: datetime) -> None:
        """Set the critical mark. A person's own mark always stays."""
        payment = (inputs or {}).get("payment") or {}
        flow = self.day.flows.get(case.expected_id) if case.expected_id else None
        movement = self.day.movement(case.movement_id)
        amount = float(flow.remaining if flow else movement.amount if movement
                       else (result or {}).get("shortfall", 0))
        ends = payment.get("due_at") or (inputs or {}).get("release_at")
        left = (datetime.fromisoformat(ends) - now).total_seconds() / 60 if ends else None
        delays = self.day.reference.delays.get(flow.counterparty_id, []) if flow else []
        case.features = case_features(
            case.type, amount, payment.get("amount") or amount, (result or {}).get("shortfall", 0),
            bool(payment.get("hard_deadline") or (inputs or {}).get("hard_deadline")), left, delays)
        if result is not None:
            rule = is_critical(result, inputs)
        else:
            rule = case.type == "feed_silent" and self._feed_matters(case)
        if result and result.get("not_confirmed"):  # the payment still needs that money, and nobody can see it
            case.rule_critical = case.critical = True
            case.critical_by, case.priority = "rule", Decimal("0.9")
            return
        if self.day.current_decision(case):
            return  # the case stays as important as it was when people decided
        case.rule_critical = rule
        chance = probability(self.model, case.features) if self.model else 0.1
        case.priority = Decimal(str(round(max(chance, 0.9 if rule else 0.0), 3)))
        if case.critical_by == "person":
            return
        case.critical = mark(self.model, case.features, rule)
        case.critical_by = "rule" if rule or not case.critical else "model"

    def _feed_matters(self, case: Case) -> bool:
        accounts = {a.id for a in self.day.reference.accounts.values() if a.feed_id == case.feed_id}
        return any(c.critical and c.account_id in accounts for c in self.day.open_cases())

    def _currency(self, account_id: int) -> str:
        return self.day.reference.accounts[account_id].currency

    def _money(self, movement: Movement) -> str:
        return show_money(movement.amount, self._currency(movement.account_id))
