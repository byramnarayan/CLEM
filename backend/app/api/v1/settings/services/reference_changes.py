"""
File:    app/api/v1/settings/services/reference_changes.py
Feature: Settings
Purpose: New and changed accounts, banks and aliases. One person loads them, and a senior who is not that person agrees.
         Before that nothing uses them. Every version and every answer stays.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.roles import may, need
from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.open_days import years_missing
from app.api.v1.facts.services.readers.upload.columns import REFERENCE_KINDS, USES
from app.api.v1.facts.services.readers.upload.reference_rows import Known, Records, account_record, bank_record
from app.api.v1.settings.services.clean_history import matching_past
from app.api.v1.settings.services.plan_changes import (
    apply_holiday,
    apply_payment,
    apply_payout,
    open_payments,
    shown_payout,
)
from app.core.clock import real_now
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.kind import is_live
from app.core.names import clean_name
from app.models import (
    Account,
    AccountDay,
    Calendar,
    Counterparty,
    CounterpartyAlias,
    Feed,
    ReferenceChange,
    RepeatingPayment,
    SourceFile,
    User,
)
from app.models.reference import LOADED
from app.reference_cache import Reference, reference_cache

FILES = "FILES"  # the feed of every account that people load files for
WORDS = {"banks": "bank", "aliases": "alias", "accounts": "account"}


def read_known(session: Session) -> Known:
    waiting = session.scalars(select(ReferenceChange).where(ReferenceChange.status == "pending"))
    return Known(reference_cache.get(session), {c.code: c for c in session.scalars(select(Calendar))},
                 {(c.kind, c.key): c.new for c in waiting},
                 {p.key: shown_payout(session, p) for p in session.scalars(select(RepeatingPayment))},
                 open_payments(session))


def propose(session: Session, kind: str, found: Records, known: Known, user: User, file: SourceFile | None) -> None:
    """One waiting row for each new or changed record."""
    versions = dict(session.execute(select(ReferenceChange.key, func.max(ReferenceChange.version))
                                    .where(ReferenceChange.kind == kind).group_by(ReferenceChange.key)).all())
    session.add_all(ReferenceChange(
        kind=kind, key=key, version=versions.get(key, 0) + 1, old=known.current(kind, key), new=record,
        file_id=file and file.id, status="pending", proposed_by_id=user.id, proposed_at=real_now())
        for key, record in found.new.items())
    session.flush()


def answer_changes(session: Session, user: User, ids: list[int], approve: bool, reason: str) -> int:
    """All of them, or none. Banks come first, because an alias or an account needs its bank."""
    need(user, "approve_reference")
    changes = list(session.scalars(select(ReferenceChange).where(ReferenceChange.id.in_(ids)).with_for_update()))
    if not changes or len(changes) != len(set(ids)) or any(c.status != "pending" for c in changes):
        raise Conflict("Someone already answered this. Look at the list again.", "answered")
    if any(c.proposed_by_id == user.id for c in changes):
        raise NotAllowed("You loaded this, so another person must approve it.")
    reason = reason.strip()[:400] if approve else need_reason(reason)
    for change in sorted(changes, key=lambda c: (REFERENCE_KINDS.index(c.kind), c.id)):
        if approve:
            APPLY[change.kind](session, change)
        change.status = "approved" if approve else "rejected"
        change.decided_by_id, change.decided_at, change.reason = user.id, real_now(), reason or None
        session.flush()
    return len(changes)


def _changed_since(change: ReferenceChange, now: dict | None) -> None:
    # A change that was asked before an update of CLEM does not know the newer columns.
    if (now and {k: v for k, v in now.items() if k in (change.old or now) or v}) != change.old:
        raise Conflict(f"{change.key} changed after this was loaded. Reject it, and load the file again.")


def _bank_named(session: Session, name: str) -> Counterparty | None:
    return session.scalar(select(Counterparty).where(Counterparty.name == name))


def _apply_bank(session: Session, change: ReferenceChange) -> None:
    new, bank = change.new, _bank_named(session, change.new["name"])
    _changed_since(change, bank and bank_record(bank))
    if bank is None:
        if session.scalar(select(CounterpartyAlias.id).where(CounterpartyAlias.clean == change.key)):
            raise Conflict(f"{new['name']} is already another name of a bank.")
        bank = Counterparty(name=new["name"], source=LOADED)
        session.add(bank)
    bank.group_name, bank.clearing_agent, bank.tolerance_minutes = new["group"], new["agent"], new["tolerance_minutes"]
    bank.bic, bank.lei = new["bic"] or None, new["lei"] or None


def _apply_alias(session: Session, change: ReferenceChange) -> None:
    bank = _bank_named(session, change.new["bank"])
    if bank is None:
        raise ClemError(f"Approve the bank {change.new['bank']} first.", "bank_first")
    if any(clean_name(name) == change.key for name in session.scalars(select(Counterparty.name))):
        raise Conflict(f"{change.new['alias']} is already the name of a bank.")
    alias = session.scalar(select(CounterpartyAlias).where(CounterpartyAlias.clean == change.key))
    if alias is None:
        alias = CounterpartyAlias(clean=change.key)
        session.add(alias)
    elif alias.counterparty_id != bank.id:
        raise Conflict(f"{change.new['alias']} already belongs to another bank.")
    alias.alias, alias.counterparty_id = change.new["alias"], bank.id


def _apply_account(session: Session, change: ReferenceChange) -> None:
    new, account = change.new, session.scalar(select(Account).where(Account.code == change.key))
    _changed_since(change, account and account_record(account))
    if account is None:
        if _bank_named(session, new["bank"]) is None:
            raise ClemError(f"Approve the bank {new['bank']} first.", "bank_first")
        account = Account(code=new["code"], currency=new["currency"], has_unscheduled=False, source=LOADED,
                          feed_id=_file_feed(session).id)
        session.add(account)
    account.name, account.correspondent = new["name"], new["bank"]
    opening, first_day = Decimal(new["opening_balance"]), date.fromisoformat(new["opening_balance_date"])
    changed = (opening, first_day) != (account.opening_balance, account.opening_balance_date)
    account.opening_balance, account.opening_balance_date = opening, first_day
    account.minimum_balance, account.may_move = Decimal(new["minimum_balance"]), new["permitted_use"] == USES[0]
    account.calendar = session.scalar(select(Calendar).where(Calendar.code == new["calendar"]))
    account.file_due_by = new.get("file_due_by") or None
    if is_live():
        _first_day(session, account, changed)


def _first_day(session: Session, account: Account, changed: bool) -> None:
    """From the first opening balance on, CLEM works out the balance of every day itself."""
    session.flush()
    if session.scalar(select(AccountDay.id).where(AccountDay.account_id == account.id).limit(1)):
        if changed:
            raise ClemError("CLEM works out the opening balance of this account itself, so it cannot be changed here. "
                            "When the bank has another figure, load its statement.", "live_balance")
        return
    today = business_date(account, real_now())
    if account.opening_balance_date != today:
        raise ClemError(f"{account.name} must start with the opening balance of today, {today}. Reject this, and load "
                        "the balance of today.", "old_opening")
    session.add(AccountDay(account_id=account.id, day=today, opening=account.opening_balance, state="given"))


APPLY = {"banks": _apply_bank, "aliases": _apply_alias, "accounts": _apply_account,
         "holidays": lambda s, c: apply_holiday(s, c, real_now()),
         "payouts": apply_payout, "payments": apply_payment}


def _file_feed(session: Session) -> Feed:
    feed = session.scalar(select(Feed).where(Feed.code == FILES))
    if feed is None:
        feed = Feed(code=FILES, name="Files that you load", limit_minutes=0, last_heartbeat=real_now(),
                    state="healthy", by_file=True)
        session.add(feed)
        session.flush()
    return feed


def list_reference(session: Session, user: User) -> dict:
    """What CLEM uses, what waits, and every earlier version."""
    ref: Reference = reference_cache.get(session)
    changes = list(session.scalars(select(ReferenceChange).order_by(ReferenceChange.id.desc())))
    files = dict(session.execute(select(SourceFile.id, SourceFile.name).where(
        SourceFile.id.in_({c.file_id for c in changes if c.file_id}))).all())
    shown = [{"id": c.id, "kind": c.kind, "key": c.key, "version": c.version, "old": c.old, "new": c.new,
              "status": c.status, "file": files.get(c.file_id), "loaded_by": ref.users[c.proposed_by_id].name,
              "loaded_at": c.proposed_at, "reason": c.reason,
              "answered_by": ref.users[c.decided_by_id].name if c.decided_by_id else None, "answered_at": c.decided_at,
              "may_answer": c.status == "pending" and may(user, "approve_reference") and c.proposed_by_id != user.id}
             for c in changes]
    names: dict[int, list[str]] = {}
    for number, text in ref.aliases.values():
        names.setdefault(number, []).append(text)
    records = {
        "accounts": [_row(a.code, a.source, account_record(a)) for a in ref.accounts.values()],
        "banks": [_row(clean_name(p.name), p.source, bank_record(p)) | {
            "aliases": sorted(names.get(p.id, [])), "history": ref.delays_from(p.id) if ref.delays.get(p.id) else None,
            "cases": len(ref.delays.get(p.id, []))} for p in ref.parties.values()],
        "aliases": [_row(clean, LOADED, {"alias": text, "bank": ref.parties[number].name})
                    for clean, (number, text) in sorted(ref.aliases.items())],
        "payouts": [_row(p.key, LOADED, shown_payout(session, p)) | {
            "id": p.id, "cleaned": len(p.cleaned), "cleaned_by": p.cleaned_by, "past": matching_past(session, p)}
            for p in session.scalars(select(RepeatingPayment).order_by(RepeatingPayment.name))]}
    for kind, rows in records.items():
        used = {row["key"] for row in rows}
        rows += [_row(c["key"], LOADED, c["new"], "not approved") for c in shown
                 if c["kind"] == kind and c["status"] == "pending" and c["key"] not in used]
        for row in rows:
            waiting = any(c["status"] == "pending" for c in shown if (c["kind"], c["key"]) == (kind, row["key"]))
            row["status"] = "change waits" if waiting and row["status"] == "approved" else row["status"]
    calendars = [{"code": c.code, "name": c.name, "time_zone": c.time_zone, "opens": c.opens, "closes": c.closes,
                  "open_days": c.open_days,
                  "years_missing": years_missing(c, business_date(Account(calendar=c), real_now())),
                  "holidays": [{"date": h.day, "name": h.name, "closes_early": h.closes_early, "counts": h.counts}
                               for h in c.holidays]} for c in session.scalars(select(Calendar).order_by(Calendar.id))]
    return {**records, "changes": shown, "calendars": calendars, "may_load": may(user, "load_files"),
            "may_approve": may(user, "approve_reference"), "may_load_holidays": may(user, "load_holidays")}


def _row(key: str, source: str, record: dict, status: str = "approved") -> dict:
    return {"key": key, "source": "made-up" if source != LOADED else "yours", "status": status, "record": record}
