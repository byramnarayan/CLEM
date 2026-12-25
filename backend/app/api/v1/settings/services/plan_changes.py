"""
File:    app/api/v1/settings/services/plan_changes.py
Feature: Settings
Purpose: What an approved holiday, repeating payout or change of one planned payment does.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.lifecycle import CLOSED
from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.upload.plan_rows import CANCEL, payment_record, payout_record
from app.api.v1.facts.services.repeating import MONTHLY, WEEKDAYS, WEEKLY
from app.api.v1.facts.services.same_payout import CANCELLED
from app.core.errors import ClemError, Conflict
from app.models import (
    Account,
    Calendar,
    CalendarHoliday,
    Case,
    CasePayment,
    Counterparty,
    ExpectedFlow,
    PaymentInstruction,
    Proposal,
    ReferenceChange,
    RepeatingPayment,
)


def apply_holiday(session: Session, change: ReferenceChange, now) -> None:
    """Only days that did not begin yet can change. A late one is kept, and only the forecast learns from it."""
    new, day = change.new, date.fromisoformat(change.new["date"])
    calendar = session.scalar(select(Calendar).where(Calendar.code == new["calendar"]))
    today = business_date(Account(calendar=calendar), now)
    known = next((h for h in calendar.holidays if h.day == day), None)
    if new.get("taken_away"):
        if known and day <= today:
            raise Conflict(f"{day} has begun or is over, so it cannot be taken away any more. Reject it.", "past_day")
        if known:
            session.delete(known)
    elif known:
        known.name = new["name"]
        if day > today:
            known.closes_early = new["closes_early"] or None
    else:
        session.add(CalendarHoliday(calendar_id=calendar.id, day=day, name=new["name"],
                                    closes_early=new["closes_early"] or None, counts=day > today, known_on=today))
    session.flush()
    session.expire(calendar, ["holidays"])


def apply_payout(session: Session, change: ReferenceChange) -> None:
    """It works from the next day on. The payments of today are in the plan already."""
    new = change.new
    account = session.scalar(select(Account).where(Account.code == new["account"]))
    bank = session.scalar(select(Counterparty).where(Counterparty.name == new["bank"]))
    if account is None or bank is None:
        raise ClemError(f"Approve the account and the bank of {new['name']} first.", "bank_first")
    row = session.scalar(select(RepeatingPayment).where(RepeatingPayment.key == change.key))
    if row is None:
        row = RepeatingPayment(key=change.key, cleaned=[])
        session.add(row)
    elif shown_payout(session, row) != change.old:
        raise Conflict(f"{new['name']} changed after this was loaded. Reject it, and load it again.")
    row.name, row.account_id, row.counterparty_id = new["name"], account.id, bank.id
    row.direction, row.amount, row.at_time = new["direction"], Decimal(new["amount"]), new["time"]
    row.hard_deadline = new["fixed_deadline"] == "yes"
    row.late_charge = Decimal(new["late_charge"]) if new["late_charge"] else None
    row.repeats, row.if_closed = new["repeats"], new["if_closed"]
    row.on_day = WEEKDAYS.index(new["on"]) if row.repeats == WEEKLY else int(new["on"]) if row.repeats == MONTHLY \
        else None
    row.starts, row.ends = date.fromisoformat(new["starts"]), date.fromisoformat(new["ends"]) if new["ends"] else None


def shown_payout(session: Session, row: RepeatingPayment) -> dict:
    return payout_record(row, session.get(Account, row.account_id).code,
                         session.get(Counterparty, row.counterparty_id).name)


def open_payments(session: Session) -> dict[str, dict]:
    """The payments of the plan that a person may still change."""
    rows = session.execute(select(ExpectedFlow, Account.code).join(
        Account, Account.id == ExpectedFlow.account_id).where(
        ExpectedFlow.status == "open", ExpectedFlow.settled_amount == 0, ExpectedFlow.kind != "funding"))
    return {flow.reference: payment_record(flow, code) for flow, code in rows}


def apply_payment(session: Session, change: ReferenceChange) -> None:
    """One payment, on its own day. The rest of a repeating payout stays as it is."""
    flow = session.scalar(select(ExpectedFlow).where(ExpectedFlow.reference == change.key))
    if flow is None or flow.status != "open" or flow.settled_amount or f"{flow.amount:.2f}" != change.old["amount"]:
        raise Conflict(f"{change.key} changed after this was asked. Reject it.", "changed")
    if session.scalar(select(PaymentInstruction.id).where(PaymentInstruction.reference == flow.reference).limit(1)):
        raise Conflict(f"The payment order of {change.key} is already with the bank. Stop it there first.", "sent")
    decided = select(Proposal.id).join(Case, Case.id == Proposal.case_id).where(
        Case.step != CLOSED, Proposal.status.in_(("pending", "approved")), or_(
            Case.expected_id == flow.id, Proposal.payment_id == flow.id,
            Case.id.in_(select(CasePayment.case_id).where(CasePayment.payment_id == flow.id))))
    if session.scalar(decided.limit(1)):
        raise Conflict(f"People already decided about funding for {change.key}. Finish that case first.", "decided")
    if change.new["action"] == CANCEL:
        flow.status = CANCELLED
    else:
        flow.amount = Decimal(change.new["amount"])
