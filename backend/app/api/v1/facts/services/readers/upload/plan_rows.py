"""
File:    app/api/v1/facts/services/readers/upload/plan_rows.py
Feature: Read bank data and match feeds (1, 2)
Purpose: The rows of the holiday file, of the repeating payouts, and of one change to one planned payment.
"""
from datetime import date

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.upload.fields import RowReader
from app.api.v1.facts.services.repeating import AFTER, BEFORE, LAST_OPEN, MONTHLY, SKIP, WEEKDAYS, WEEKLY
from app.core.names import clean_name
from app.models import Account, Calendar, ExpectedFlow, RepeatingPayment

CHANGE, CANCEL = "change", "cancel"


def holiday_key(calendar: str, day: date | str) -> str:
    return f"{calendar} {day}"


def holiday_record(calendar: Calendar, h) -> dict:
    return {"calendar": calendar.code, "date": h.day.isoformat(), "name": h.name, "closes_early": h.closes_early or "",
            "taken_away": ""}


def taken_away(calendars: dict[str, Calendar], found: dict[str, dict], now) -> dict[str, dict]:
    """A file holds the whole year of a calendar. A later day that CLEM knows, and the file does not, goes away."""
    years = {(r["calendar"], r["date"][:4]) for r in found.values()}
    gone = {}
    for calendar in calendars.values():
        today = business_date(Account(calendar=calendar), now)
        for h in calendar.holidays:
            key = holiday_key(calendar.code, h.day)
            if h.day > today and (calendar.code, str(h.day.year)) in years and key not in found:
                gone[key] = holiday_record(calendar, h) | {"taken_away": "yes"}
    return gone


def holiday(r: RowReader, known) -> tuple[str, str, dict]:
    calendar = known.calendars.get(str(r.raw("calendar") or "").upper())
    if calendar is None:
        r.wrong("calendar", f"Use one of: {', '.join(sorted(known.calendars))}.")
    day, name = r.day(), r.text("name", 80)
    early = r.clock("closes_early") if r.raw("closes_early") else ""
    if early and calendar and calendar.closes and early >= calendar.closes:
        r.wrong("closes_early", f"This calendar closes at {calendar.closes} every day, so this is not early.")
    code = calendar.code if calendar else ""
    return "date", holiday_key(code, day) if day else "", {
        "calendar": code, "date": day and day.isoformat(), "name": name, "closes_early": early, "taken_away": ""}


def payout_record(p: RepeatingPayment, account: str, bank: str) -> dict:
    on = "" if p.on_day is None else WEEKDAYS[p.on_day] if p.repeats == WEEKLY else str(p.on_day)
    return {"name": p.name, "account": account, "bank": bank, "direction": p.direction, "amount": f"{p.amount:.2f}",
            "time": p.at_time, "repeats": p.repeats, "on": on, "if_closed": p.if_closed,
            "fixed_deadline": "yes" if p.hard_deadline else "no",
            "late_charge": "" if p.late_charge is None else f"{p.late_charge:.2f}", "starts": p.starts.isoformat(),
            "ends": p.ends.isoformat() if p.ends else ""}


def payout(r: RowReader, known) -> tuple[str, str, dict]:
    name = r.text("name", 40)
    if name and not clean_name(name):
        r.wrong("name", "A name needs letters or numbers.")
    account, bank = r.account(), r.party(required=True, column="bank")
    direction, amount, at = r.one_of("direction", ("in", "out")), r.amount(), r.clock()
    repeats = r.one_of("repeats", (WEEKLY, MONTHLY, LAST_OPEN))
    charge = r.amount("late_charge", required=False)
    starts, ends = r.day("starts"), r.day("ends") if r.raw("ends") else None
    if starts and ends and ends < starts:
        r.wrong("ends", "This is before the start.")
    return "name", clean_name(name), {
        "name": name, "account": account.code if account else "", "bank": bank, "direction": direction,
        "amount": f"{amount or 0:.2f}", "time": at, "repeats": repeats, "on": _on(r, repeats),
        "if_closed": r.one_of("if_closed", (BEFORE, AFTER, SKIP)),
        "fixed_deadline": r.one_of("fixed_deadline", ("yes", "no"), if_empty="no"),
        "late_charge": "" if charge is None else f"{charge:.2f}", "starts": starts and starts.isoformat(),
        "ends": ends.isoformat() if ends else ""}


def _on(r: RowReader, repeats: str) -> str:
    if repeats == WEEKLY:
        return r.one_of("on", WEEKDAYS)
    if repeats == MONTHLY:
        if r.raw("on") in (None, ""):
            r.wrong("on", "Write the day of the month, from 1 to 31.")
        return str(r.whole("on", 1, 31, 1))
    if r.raw("on") not in (None, ""):
        r.wrong("on", f"Leave this empty for {LAST_OPEN}.")
    return ""


def payment_record(flow: ExpectedFlow, account: str) -> dict:
    """What the plan says now, to compare it with a wish to change it."""
    return {"reference": flow.reference, "account": account, "action": "planned", "amount": f"{flow.amount:.2f}",
            "why": ""}


def payment(r: RowReader, known) -> tuple[str, str, dict]:
    reference = r.text("reference", 60)
    now = known.payments.get(reference)
    if reference and now is None:
        r.wrong("reference", "Only a planned payment that is still open, and that nothing paid yet, can be changed. "
                             "Money that CLEM moves is changed on its case.")
    action, amount = r.one_of("action", (CHANGE, CANCEL)), None
    if action == CHANGE:
        amount = r.amount()
        if now and amount is not None and f"{amount:.2f}" == now["amount"]:
            r.wrong("amount", "This is the amount that the plan has already.")
    return "reference", reference, {
        "reference": reference, "account": now["account"] if now else "", "action": action,
        "amount": f"{amount:.2f}" if amount is not None else now["amount"] if now else "", "why": r.text("why", 200)}
