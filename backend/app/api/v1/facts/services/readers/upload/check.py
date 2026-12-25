"""
File:    app/api/v1/facts/services/readers/upload/check.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Turns the rows of a file into bank events, or into a list of problems. It saves nothing.
Moved:   from app/facts/upload/check.py. Only the imports changed.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.api.v1.facts.services.entry_check import WHY, EntryDates, business_date, check_entry
from app.api.v1.facts.services.readers.base import EntryRefs, NormalEvent, real_reference
from app.api.v1.facts.services.readers.event_store import same_values
from app.api.v1.facts.services.readers.upload.fields import RowReader
from app.api.v1.facts.services.readers.upload.problems import RowProblem
from app.api.v1.facts.services.readers.upload.read_file import Row
from app.worker.day import Day

SOURCE = "uploaded file"
UETR = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
OUR_OWN = "CLEM-"  # CLEM uses this for the funding that people approve


@dataclass
class Checked:
    rows: int
    events: list[NormalEvent] = field(default_factory=list)
    problems: list[RowProblem] = field(default_factory=list)


def check_rows(kind: str, rows: list[Row], number_format: str, day: Day, loaded: dict[str, dict]) -> Checked:
    """`loaded` holds what earlier files brought, by message id. The same row again is fine; a changed row is not."""
    result = Checked(len(rows))
    first_row: dict[str, int] = {}
    in_plan = {f.reference for f in day.flows.values()}
    for row in rows:
        reader = RowReader(row, day.reference, day.now, number_format)
        key_column, event = READERS[kind](reader)
        if event.message_id in first_row:
            reader.wrong(key_column, f"Row {first_row[event.message_id]} already has this. Remove one of them.")
        first_row.setdefault(event.message_id, row.number)
        before = loaded.get(event.message_id)
        if before is not None and not same_values(before, event.payload) and not reader.problems:
            reader.wrong(key_column, "This was loaded before with other values. CLEM does not change loaded data. "
                                     "Use a new reference.")
        if before is None and kind == "expected_flows" and event.payload["reference"] in in_plan:
            reader.wrong(key_column, "Today's plan already has this reference. Use a new one.")
        result.problems += reader.problems
        if not reader.problems:
            result.events.append(event)
    return result


def _expected(r: RowReader) -> tuple[str, NormalEvent]:
    reference = r.text("reference", 60)
    if reference.upper().startswith(OUR_OWN):
        r.wrong("reference", f"References that start with {OUR_OWN} belong to CLEM. Use another one.")
    account, party = r.account(), r.party(required=True)
    direction = r.one_of("direction", ("in", "out"))
    kind = r.text("kind", 40)
    if kind.lower() == "funding":
        r.wrong("kind", "Only CLEM can create funding, after two people approve it. Use another word.")
    amount, currency, due = r.amount(), r.currency(account), r.moment()
    fixed = r.one_of("fixed_deadline", ("yes", "no"), if_empty="no")
    charge = r.amount("late_charge", required=False)
    if charge is not None and direction == "in":
        r.wrong("late_charge", "Only money we pay can have a late charge. Leave this empty.")
    uetr = r.text("uetr", 40, required=False).lower() or None
    if uetr and not UETR.fullmatch(uetr):
        r.wrong("uetr", "This is not a UETR. It looks like eb6305c9-1f7f-49de-aed0-16487c27b42d. Or leave it empty.")
    if due is not None and direction == "out" and due <= r.now:
        r.wrong("time", "This payment time has already passed. Use a later time.")
    return "reference", NormalEvent(SOURCE, f"flow:{reference}", "expected_flow", r.now, {
        "reference": reference, "account": account and account.code, "currency": currency, "counterparty": party,
        "direction": direction, "kind": kind, "amount": _plain(amount), "due_at": due and due.isoformat(),
        "hard_deadline": fixed == "yes", "late_charge": _plain(charge), **({"uetr": uetr} if uetr else {})})


def _movement(r: RowReader) -> tuple[str, NormalEvent]:
    number, reference = r.text("bank_reference", 60), r.text("reference", 80)
    account, party = r.account(), r.party(required=False)
    direction = r.one_of("direction", ("in", "out"))
    amount, currency, booked = r.amount(), r.currency(account), r.any_moment()
    dates = EntryDates(booked_at=booked)
    if booked is not None:  # the same check as every other bank file. Here a held row stops the whole file
        result, today = check_entry(account, dates, r.now), business_date(account, r.now)
        if result.held:
            r.wrong("time" if result.booking_date == today else "date", f"{WHY[result.state]}. Today is {today}.")
    code = account.code if account else ""
    return "bank_reference", NormalEvent(SOURCE, f"move:{code}:{number}", "cash_movement", booked or r.now, {
        "bank_reference": number, "reference": reference, "account": code, "currency": currency,
        "counterparty": party, "direction": direction, "amount": _plain(amount),
        "booked_at": booked and booked.isoformat()}, dates=dates,
        refs=EntryRefs(servicer_ref=real_reference(number), end_to_end_id=real_reference(reference)))


def _plain(amount) -> str | None:
    return None if amount is None else f"{amount:.2f}"


READERS: dict[str, Callable[[RowReader], tuple[str, NormalEvent]]] = {
    "expected_flows": _expected, "bank_movements": _movement}
