"""
File:    app/api/v1/facts/services/readers/upload/check.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Turns the rows of a file into facts, or into a list of problems. It saves nothing.
Moved:   from app/facts/upload/check.py. Only the imports changed.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from app.api.v1.facts.services.entry_check import HELD_FUTURE, WHY, EntryDates, business_date, check_entry
from app.api.v1.facts.services.readers.base import EntryRefs, NormalEvent, real_reference
from app.api.v1.facts.services.readers.event_store import same_values
from app.api.v1.facts.services.readers.upload.fields import RowReader
from app.api.v1.facts.services.readers.upload.problems import RowProblem
from app.api.v1.facts.services.readers.upload.read_file import Row
from app.api.v1.facts.services.repeating import MARK
from app.worker.day import Day

SOURCE = "uploaded file"
UETR = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
OUR_OWN = "CLEM-"  # CLEM uses this for the funding that people approve
PAST_DELAY, PAST_SLOT = "past_delay", "past_slot"  # history. These are never cash of today
MOST_DELAY = 30 * 24 * 60  # minutes
SLOTS = [f"{8 + n // 2:02d}:{n % 2 * 30:02d}" for n in range(20)]  # the half hours of the forecast


@dataclass
class Checked:
    rows: int
    events: list[NormalEvent] = field(default_factory=list)
    problems: list[RowProblem] = field(default_factory=list)
    bad: list["BadRow"] = field(default_factory=list)
    held: int = 0  # rows that load, but that a person must look at before they can count


@dataclass(frozen=True)
class BadRow:
    """A row that CLEM cannot read safely. It keeps what the file said, so a person can correct it."""

    row: Row
    key: str  # what the row is about. The corrected row has the same one
    accounts: tuple[str, ...]  # the accounts that may miss this row
    problems: list[RowProblem]


def check_rows(kind: str, rows: list[Row], number_format: str, day: Day, loaded: dict[str, dict],
               same: Callable[[dict, dict], bool] | None = None) -> Checked:
    """`loaded` holds what earlier files brought, by message id. The same row again is fine; a changed row is not."""
    result, bad = Checked(len(rows)), []
    first_row: dict[str, int] = {}
    in_plan = {f.reference for f in day.flows.values()} | day.planned_before()
    for row in rows:
        reader = RowReader(row, day.reference, day.now, number_format)
        key_column, event = READERS[kind](reader)
        if event.message_id in first_row:
            reader.wrong(key_column, f"Row {first_row[event.message_id]} already has this. Remove one of them.")
        first_row.setdefault(event.message_id, row.number)
        before = loaded.get(event.message_id)
        if before is not None and not (same or same_values)(before, event.payload) and not reader.problems:
            reader.wrong(key_column, "This was loaded before with other values. CLEM does not change loaded data. "
                                     "Use a new reference.")
        if before is None and kind == "expected_flows" and event.payload["reference"] in in_plan:
            reader.wrong(key_column, "Today's plan already has this reference. Use a new one.")
        result.problems += reader.problems
        if reader.problems:
            bad.append((row, row_key(event), str(reader.raw("account") or ""), reader.problems))
            continue
        result.events.append(event)
        result.held += reader.must_ask
    named = {str(row.values.get("account") or "").strip() for row in rows} & set(day.reference.account_by_code)
    known = {code for kind_, code in day.reference.waiting if kind_ == "accounts"} | set(day.reference.account_by_code)
    # A row without a clear account may belong to any account of the file.
    result.bad = [BadRow(row, key, (code,) if code in known else tuple(sorted(named)), problems)
                  for row, key, code, problems in bad]
    return result


def row_key(event: NormalEvent) -> str:
    """What the row is about, without the account, because that may be the mistake. Empty when the row does not say."""
    if event.type == "cash_movement":
        return f"move:{event.payload['bank_reference']}"[:200] if event.payload["bank_reference"] else ""
    return event.message_id[:200] if event.type != "expected_flow" or event.payload["reference"] else ""


def _expected(r: RowReader) -> tuple[str, NormalEvent]:
    reference = r.text("reference", 60)
    if reference.upper().startswith(OUR_OWN):
        r.wrong("reference", f"References that start with {OUR_OWN} belong to CLEM. Use another one.")
    if reference.upper().startswith(MARK):
        r.wrong("reference", f"References that start with {MARK} belong to repeating payouts. Use another one.")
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
    if booked is not None:  # the same check as every other bank file. A row of an earlier day is held
        result, today = check_entry(account, dates, r.now), business_date(account, r.now)
        if result.state == HELD_FUTURE:
            r.wrong("time" if result.booking_date == today else "date", f"{WHY[result.state]}. Today is {today}.")
        r.must_ask = result.held or bool(party) and r.reference.party(party) is None
    code = account.code if account else ""
    return "bank_reference", NormalEvent(SOURCE, f"move:{code}:{number}", "cash_movement", booked or r.now, {
        "bank_reference": number, "reference": reference, "account": code, "currency": currency,
        "counterparty": party, "direction": direction, "amount": _plain(amount),
        "booked_at": booked and booked.isoformat()}, dates=dates,
        refs=EntryRefs(servicer_ref=real_reference(number), end_to_end_id=real_reference(reference)))


def _plain(amount) -> str | None:
    return None if amount is None else f"{amount:.2f}"


def delay_key(party_id: object, due: datetime | None, amount: Decimal | None) -> str:
    """One past receipt. The database gives a moment in another time zone, so the zone is always the same here."""
    return f"delay:{party_id}:{due.astimezone(UTC).strftime("%Y%m%d%H%M") if due else ""}:{_plain(amount)}"


def _past_delay(r: RowReader) -> tuple[str, NormalEvent]:
    party, due, came, amount = r.party(required=True, column="bank"), r.exact_time("expected_time"), \
        r.exact_time("actual_time"), r.amount()
    known, delay = r.reference.party(party), 0
    if due and came:
        delay = round((came - due).total_seconds() / 60)
        if max(due, came) >= r.now:
            r.wrong("actual_time" if came >= r.now else "expected_time", "This is in the future. History is the past.")
        elif abs(delay) > MOST_DELAY:
            r.wrong("actual_time", "This is more than 30 days from the expected time. Check both dates.")
    name = delay_key(known.id if known else party, due, amount)
    return "actual_time", NormalEvent(SOURCE, name, PAST_DELAY, due or r.now, {
        "party_id": known and known.id, "delay": delay, "due_at": due and due.isoformat(), "amount": _plain(amount)})


def _past_unplanned(r: RowReader) -> tuple[str, NormalEvent]:
    account, day, clock, amount = r.account(), r.day(), r.clock("half_hour"), r.signed("net_amount")
    slot = SLOTS.index(clock) if clock in SLOTS else None
    if clock and slot is None:
        r.wrong("half_hour", f"Write the start of a half hour from {SLOTS[0]} to {SLOTS[-1]}.")
    if day and day >= business_date(account, r.now):
        r.wrong("date", "Only days before today are history.")
    return "half_hour", NormalEvent(SOURCE, f"slot:{account.id if account else ''}:{day}:{clock}", PAST_SLOT, r.now, {
        "account_id": account and account.id, "day": day and day.isoformat(), "slot": slot, "amount": _plain(amount)})


READERS: dict[str, Callable[[RowReader], tuple[str, NormalEvent]]] = {
    "expected_flows": _expected, "bank_movements": _movement, "past_delays": _past_delay,
    "past_unplanned": _past_unplanned}
