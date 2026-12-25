"""
File:    app/api/v1/simulator/services/demo_buttons.py
Feature: Demo bank (12)
Purpose: The buttons on the demo control panel. Each one changes what the simulated bank does next.
Moved:   from app/simulator/scenarios.py. Only the imports changed.
"""
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.facts.services.readers.event_ids import load_ids
from app.api.v1.simulator.services.day_plan import cash
from app.core.clock import at_local, zone
from app.core.errors import ClemError
from app.models import AppState, Counterparty, ExpectedFlow, SimEvent
from app.worker.day import BORROW_TODAY

HERO, HERO_PAYMENT, FLEXIBLE = "KST-88210", "CLR-4471", "SUP-7720"
Scenario = Callable[[Session, datetime], None]


def _waiting(session: Session, label: str) -> SimEvent:
    event = session.scalar(select(SimEvent).where(SimEvent.label == label, SimEvent.done.is_(False))
                           .order_by(SimEvent.id).limit(1))
    if event is None:
        raise ClemError("That has already happened today. Reset the demo day to try it again.", "too_late")
    return event


def _add_cash(session: Session, at: datetime, label: str, **data) -> None:
    session.add(SimEvent(due_at=at, kind="cash", label=label, payload=cash(**data), done=False))


def receipt_lands(session: Session, now: datetime) -> None:
    """The late $6M arrives at 13:50, or in one minute if it is later than that."""
    _waiting(session, HERO).due_at = max(at_local(now.astimezone(zone()).date(), "13:50"), now + timedelta(minutes=1))


def part_payment(session: Session, now: datetime) -> None:
    """$4M of the $6M arrives now. The rest still comes late."""
    event = _waiting(session, HERO)
    if Decimal(event.payload["amount"]) < 6_000_000:
        raise ClemError("The part payment was already sent.", "too_late")
    event.payload = {**event.payload, "amount": "2000000"}
    _add_cash(session, now, f"{HERO} part", account="NOSTRO-USD-1", direction="in", amount="4000000",
              reference=HERO, party="Kestrel Bank")


def flexible_deadline(session: Session, now: datetime) -> None:
    """The $8M payment can now be late for a $500 charge."""
    flow = session.scalar(select(ExpectedFlow).where(ExpectedFlow.reference == HERO_PAYMENT))
    if flow.status != "open":
        raise ClemError("The payment has already finished today.", "too_late")
    flow.hard_deadline, flow.late_charge = False, Decimal(500)


def _set_broken(session: Session, codes: list[str]) -> None:
    session.get(AppState, "broken_feeds").value = {"codes": codes}


def break_feed(session: Session, now: datetime) -> None:
    """Meridian Bank stops sending. Money may still move, but CLEM cannot see it."""
    _set_broken(session, ["MERIDIAN"])


def restore_feed(session: Session, now: datetime) -> None:
    """The feed comes back, and the missed messages are read in order."""
    _set_broken(session, [])


def wrong_amount(session: Session, now: datetime) -> None:
    """The $7.8M interest payment is entered as $900M."""
    event = _waiting(session, "INT-2207")
    if event.kind != "instruction":
        raise ClemError("That payment was already sent today.", "too_late")
    event.due_at = now
    event.payload = {**event.payload, "amount": "900000000"}


def duplicate_credit(session: Session, now: datetime) -> None:
    """A credit that was already booked this morning comes again."""
    _add_cash(session, now, "duplicate", account="NOSTRO-USD-1", direction="in", amount="1500000",
              reference="ALD-10221", party="Aldgate Bank")


def many_late(session: Session, now: datetime) -> None:
    """Six more receipts are very late today, so history is no longer a safe guide."""
    account = session.scalar(select(ExpectedFlow).where(ExpectedFlow.reference == "JUN-3301"))
    if session.scalar(select(ExpectedFlow.id).where(ExpectedFlow.reference == "STR-1")):
        raise ClemError("The late receipts were already added.", "too_late")
    parties = {p.name: p.id for p in session.scalars(select(Counterparty))}
    names = ("Juniper Bank", "Marlow Savings", "Oakhurst Bank", "Aldgate Bank", "Fenwick Trust",
             "Juniper Bank")
    ids = load_ids(session)
    for number, name in enumerate(names, start=1):
        session.add(ExpectedFlow(
            id=ids.next(ExpectedFlow),
            reference=f"STR-{number}", account_id=account.account_id, counterparty_id=parties[name],
            direction="in", kind="Trade settlement", amount=Decimal(150_000 + 25_000 * number),
            due_at=now - timedelta(minutes=110 + 5 * number), hard_deadline=False, late_charge=None,
            settled_amount=Decimal(0), status="open"))


def unusual_cash(session: Session, now: datetime) -> None:
    """$1.1M of unscheduled cash leaves the Operations account."""
    _add_cash(session, now, "unusual", account="OPS-USD-1", direction="out", amount="1100000",
              reference="MISC-X1", party="", unscheduled=True)


def bank_reply(session: Session, now: datetime) -> None:
    """Kestrel Bank answers our question about the missing money."""
    text = ("Regarding your query on KST-88210: the payment is under review by our compliance team. "
            "We expect to release it later this afternoon. No cancellation has been requested.")
    session.add(SimEvent(due_at=now, kind="message", label="reply", done=False,
                         payload={"counterparty": "Kestrel Bank", "text": text}))


def lender_does_not_pay(session: Session, now: datetime) -> None:
    """The newest approved loan never arrives. Only money that the simulated lender was going to send can be lost."""
    loans = select(ExpectedFlow.reference).where(
        ExpectedFlow.kind == "funding", ExpectedFlow.direction == "in", ExpectedFlow.status == "open")
    sent = select(SimEvent.label).where(SimEvent.kind == "cash")  # our own transfers also have an "-OUT" side
    waiting = session.scalars(select(SimEvent).where(
        SimEvent.kind == "cash", SimEvent.done.is_(False), SimEvent.label.in_(loans),
        (SimEvent.label + "-OUT").not_in(sent)).order_by(SimEvent.id.desc()).limit(1)).first()
    if waiting is None:
        raise ClemError("No approved loan is on its way. Approve a loan first.", "too_late")
    session.delete(waiting)


def low_borrowing(session: Session, now: datetime) -> None:
    """The bank that lends to us offers only $2M today, so borrowing alone cannot cover the gap."""
    session.merge(AppState(key=BORROW_TODAY, value={"limit": "2000000"}))


def flexible_payment(session: Session, now: datetime) -> None:
    """A $400,000 supplier payment is added at 14:15. It may leave later today for a $50 charge."""
    due = at_local(now.astimezone(zone()).date(), "14:15")
    if now >= due - timedelta(minutes=15):
        raise ClemError("It is too late to add this payment. Reset the demo day to try it again.", "too_late")
    if session.scalar(select(ExpectedFlow.id).where(ExpectedFlow.reference == FLEXIBLE)):
        raise ClemError("This payment was already added.", "too_late")
    main = session.scalar(select(ExpectedFlow).where(ExpectedFlow.reference == HERO_PAYMENT))
    party = session.scalar(select(Counterparty).where(Counterparty.name == "Fenwick Trust"))
    session.add(ExpectedFlow(
        id=load_ids(session).next(ExpectedFlow), reference=FLEXIBLE, account_id=main.account_id,
        counterparty_id=party.id, direction="out", kind="Supplier payment", amount=Decimal(400_000), due_at=due,
        hard_deadline=False, late_charge=Decimal(50), settled_amount=Decimal(0), status="open"))
    session.add(SimEvent(due_at=due, kind="settle", label=FLEXIBLE, done=False, payload={
        "account": "NOSTRO-USD-1", "reference": FLEXIBLE, "party": party.name}))


SCENARIOS: dict[str, tuple[str, str, Scenario]] = {
    "receipt_lands": ("The late $6M lands at 13:50", "The case ends with no borrowing.", receipt_lands),
    "part_payment": ("Send $4M of the $6M", "The shortfall is worked out again.", part_payment),
    "flexible_deadline": ("Make the $8M payment flexible", "Being late costs only $500, so waiting "
                          "becomes the better choice.", flexible_deadline),
    "low_borrowing": ("Only $2M can be borrowed", "No single source is enough, so CLEM combines several.",
                      low_borrowing),
    "flexible_payment": ("Add a flexible payment at 14:15", "$400,000 that can leave later for a $50 charge.",
                         flexible_payment),
    "lender_does_not_pay": ("The lender does not pay", "The newest approved loan never arrives.",
                            lender_does_not_pay),
    "break_feed": ("Break the Meridian feed", "After 15 minutes of silence, CLEM stops saying wait.",
                   break_feed),
    "restore_feed": ("Restore the feed", "Missed messages are read in order.", restore_feed),
    "wrong_amount": ("Send $900M instead of $7.8M", "CLEM advises a hold before release.", wrong_amount),
    "duplicate_credit": ("Send a credit twice", "The second one is not counted as cash.",
                         duplicate_credit),
    "many_late": ("Make many receipts late", "CLEM stops trusting history for today.", many_late),
    "unusual_cash": ("Unusual cash leaves Operations", "It becomes a case only if a payment could be "
                     "affected.", unusual_cash),
    "bank_reply": ("Kestrel Bank sends a reply", "The small model reads why the money is late.",
                   bank_reply),
}


DEMO_ONLY = {"lender_does_not_pay"}  # these buttons need DEMO_MODE=true


def play(session: Session, name: str, now: datetime) -> None:
    if name not in SCENARIOS:
        raise ClemError("This demo button does not exist.", "bad_scenario")
    SCENARIOS[name][2](session, now)
    session.flush()
