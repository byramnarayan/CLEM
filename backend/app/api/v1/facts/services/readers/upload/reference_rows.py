"""
File:    app/api/v1/facts/services/readers/upload/reference_rows.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Turns the rows of an accounts, banks or aliases file into records, or into a list of problems. It saves
         nothing.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.upload.check import OUR_OWN
from app.api.v1.facts.services.readers.upload.columns import GROUPS, USES
from app.api.v1.facts.services.readers.upload.fields import RowReader
from app.api.v1.facts.services.readers.upload.plan_rows import (
    holiday,
    holiday_key,
    holiday_record,
    payment,
    payout,
    taken_away,
)
from app.api.v1.facts.services.readers.upload.problems import RowProblem
from app.api.v1.facts.services.readers.upload.read_file import Row
from app.core.kind import is_live
from app.core.names import clean_name
from app.models import Account, Calendar, Counterparty
from app.reference_cache import Reference

CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,39}")
BIC = re.compile(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?")
LEI = re.compile(r"[A-Z0-9]{18}[0-9]{2}")
USUAL_TOLERANCE, MOST_TOLERANCE = 15, 240


@dataclass(frozen=True)
class Known:
    """What CLEM uses now, and what still waits for a second person."""

    reference: Reference
    calendars: dict[str, Calendar]
    waiting: dict[tuple[str, str], dict]  # by kind and key
    payouts: dict[str, dict] = field(default_factory=dict)  # by key
    payments: dict[str, dict] = field(default_factory=dict)  # by reference: what is still open in the plan

    def current(self, kind: str, key: str) -> dict | None:
        ref = self.reference
        if kind == "accounts":
            return account_record(found) if (found := ref.account_by_code.get(key)) else None
        if kind == "banks":
            return bank_record(found) if (found := ref.party(key)) and clean_name(found.name) == key else None
        if kind == "payouts":
            return self.payouts.get(key)
        if kind == "payments":
            return self.payments.get(key)
        if kind == "holidays":
            return next((holiday_record(c, h) for c in self.calendars.values() for h in c.holidays
                         if holiday_key(c.code, h.day) == key), None)
        found = ref.aliases.get(key)
        return {"alias": found[1], "bank": ref.parties[found[0]].name} if found else None

    def bank_name(self, name: str) -> str | None:
        """The bank with this name: one that CLEM uses, or a new one that waits."""
        found = self.reference.party(name)
        waiting = self.waiting.get(("banks", clean_name(name)))
        return found.name if found else waiting["name"] if waiting else None


@dataclass
class Records:
    rows: int
    new: dict[str, dict] = field(default_factory=dict)  # by key: a new record, or a change
    already_known: int = 0
    problems: list[RowProblem] = field(default_factory=list)


def account_record(a: Account) -> dict:
    return {"code": a.code, "name": a.name, "bank": a.correspondent, "currency": a.currency,
            "opening_balance": f"{a.opening_balance:.2f}",
            "opening_balance_date": a.opening_balance_date and a.opening_balance_date.isoformat(),
            "minimum_balance": f"{a.minimum_balance or 0:.2f}", "permitted_use": USES[0] if a.may_move else USES[1],
            "calendar": a.calendar.code if a.calendar else "", "file_due_by": a.file_due_by or ""}


def bank_record(p: Counterparty) -> dict:
    return {"name": p.name, "group": p.group_name, "bic": p.bic or "", "lei": p.lei or "", "agent": p.clearing_agent,
            "tolerance_minutes": p.tolerance_minutes}


def check_reference(kind: str, rows: list[Row], number_format: str, known: Known, now: datetime,
                    whole: bool = True) -> Records:
    """Every mistake in the whole file is listed. One mistake stops the file. `whole` is False for a row of the
    screen."""
    result, first_row = Records(len(rows)), {}
    for row in rows:
        reader = RowReader(row, known.reference, now, number_format)
        column, key, record = READERS[kind](reader, known)
        if key and key in first_row:
            reader.wrong(column, f"Row {first_row[key]} already has this. Remove one of them.")
        first_row.setdefault(key, row.number)
        waiting = known.waiting.get((kind, key))
        if waiting is not None and waiting != record and not reader.problems:
            reader.wrong(column, "Another version of this waits for a senior. It must be answered first.")
        result.problems += reader.problems
        if reader.problems:
            continue
        if record in (waiting, known.current(kind, key)):
            result.already_known += 1
        else:
            result.new[key] = record
    if kind == "holidays" and whole and not result.problems:
        seen = {key: known.current(kind, key) or result.new.get(key) for key in first_row if key}
        gone = taken_away(known.calendars, {k: r for k, r in seen.items() if r}, now)
        result.new |= {key: r for key, r in gone.items() if known.waiting.get((kind, key)) != r}
    return result


def _bank(r: RowReader, known: Known) -> tuple[str, str, dict]:
    name, key = r.text("name", 80), clean_name(str(r.raw("name") or ""))
    if name and not key:
        r.wrong("name", "A name needs letters or numbers.")
    if name.upper().startswith(OUR_OWN):
        r.wrong("name", f"Names that start with {OUR_OWN} belong to CLEM. Use another one.")
    known_as = known.bank_name(name)
    if known_as and known_as != name:
        r.wrong("name", f"CLEM knows this bank as {known_as}. Use that name.")
    taken = known.waiting.get(("aliases", key))
    if taken and not known_as:
        r.wrong("name", f"This waits as another name of {taken['bank']}. An alias belongs to one bank.")
    group = r.one_of("group", GROUPS)
    bic, lei = r.text("bic", 11, required=False).upper(), r.text("lei", 20, required=False).upper()
    if bic and not BIC.fullmatch(bic):
        r.wrong("bic", "A BIC has 8 or 11 characters, for example ABCDUS33. Or leave it empty.")
    if lei and not LEI.fullmatch(lei):
        r.wrong("lei", "An LEI has 20 characters, and the last two are digits. Or leave it empty.")
    agent = r.text("agent", 80, required=False)
    return "name", key, {"name": name, "group": group, "bic": bic, "lei": lei, "agent": agent or name,
                         "tolerance_minutes": r.whole("tolerance_minutes", 0, MOST_TOLERANCE, USUAL_TOLERANCE)}


def _alias(r: RowReader, known: Known) -> tuple[str, str, dict]:
    alias, wanted = r.text("alias", 80), r.text("bank", 80)
    key, bank = clean_name(alias), known.bank_name(wanted)
    if wanted and bank is None:
        r.wrong("bank", "CLEM does not know this bank. Load it in the banks file first.")
    if alias and not key:
        r.wrong("alias", "An alias needs letters or numbers.")
    used_by = known.bank_name(alias) if key else None
    if used_by is None and (waiting := known.waiting.get(("aliases", key))):
        used_by = waiting["bank"]
    if bank and used_by and used_by != bank:
        r.wrong("alias", f"This already means {used_by}. An alias belongs to one bank.")
    elif bank and key == clean_name(bank):
        r.wrong("alias", "This is the name of the bank itself, so it needs no alias.")
    return "alias", key, {"alias": alias, "bank": bank or wanted}


def _account(r: RowReader, known: Known) -> tuple[str, str, dict]:
    code, name, wanted = r.text("code", 40), r.text("name", 80), r.text("bank", 80)
    if code and (not CODE.fullmatch(code) or code.upper().startswith(OUR_OWN)):
        r.wrong("code", f"Use letters, digits and - only, 2 to 40 of them, and not {OUR_OWN} at the start.")
    if name and any(a.name == name and a.code != code for a in known.reference.accounts.values()):
        r.wrong("name", "Another account already has this name.")
    before = known.reference.account_by_code.get(code)
    bank = known.bank_name(wanted) or (wanted if before and before.correspondent == wanted else None)
    if wanted and bank is None:
        r.wrong("bank", "CLEM does not know this bank. Load it in the banks file first.")
    currency = str(r.raw("currency") or "").upper()
    if currency != "USD":
        r.wrong("currency", "CLEM works with USD accounts only. An account in another currency cannot be added.")
    opening, lowest = r.signed("opening_balance"), r.signed("minimum_balance", if_empty=Decimal(0))
    if lowest is not None and lowest < 0:
        r.wrong("minimum_balance", "This cannot be below zero.")
    use = r.one_of("permitted_use", USES, if_empty=USES[1])
    place = known.calendars.get(str(r.raw("calendar") or "").upper())
    if r.raw("calendar") and place is None:
        r.wrong("calendar", f"Use one of: {', '.join(sorted(known.calendars))}. Or leave it empty.")
    if is_live() and not r.raw("calendar"):
        r.wrong("calendar", f"Every account needs a business day. Use one of: {', '.join(sorted(known.calendars))}.")
    due_by = r.clock("file_due_by") if r.raw("file_due_by") else ""
    day = r.day("opening_balance_date")
    today = business_date(Account(calendar=place), r.now)
    if day and day > today:
        r.wrong("opening_balance_date", f"This is in the future. The business day of this account is {today}.")
    return "code", code, {
        "code": code, "name": name, "bank": bank or wanted, "currency": currency,
        "opening_balance": f"{opening or 0:.2f}",
        "opening_balance_date": day and day.isoformat(), "minimum_balance": f"{lowest or 0:.2f}", "permitted_use": use,
        "calendar": place.code if place else "", "file_due_by": due_by}


READERS: dict[str, Callable[[RowReader, Known], tuple[str, str, dict]]] = {
    "banks": _bank, "aliases": _alias, "accounts": _account, "holidays": holiday, "payouts": payout,
    "payments": payment}
