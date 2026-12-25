"""
File:    app/api/v1/simulator/services/seed.py
Feature: Demo bank (12)
Purpose: Creates the made-up bank. Reference data is made once. The demo day can be reset at any
         time.
Moved:   from app/simulator/seed.py. Only the imports changed.
"""
from datetime import timedelta
from decimal import Decimal

import numpy as np
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.base import NormalEvent
from app.api.v1.facts.services.readers.event_ids import load_ids
from app.api.v1.facts.services.readers.event_store import save_events
from app.api.v1.facts.services.repeating import payments_for
from app.api.v1.simulator.services.bank_data import (
    ACCOUNTS,
    FEEDS,
    PARTIES,
    past_delays,
    past_unscheduled,
    today_unscheduled,
)
from app.api.v1.simulator.services.day_plan import expected_events, planned_events
from app.api.v1.simulator.services.people import PEOPLE
from app.core.clock import at_local, local_today, real_now
from app.core.config import get_settings
from app.core.database import SCHEMA
from app.core.security import hash_password
from app.core.settings_store import CATALOGUE, PLANNER, current_settings
from app.models import (
    Account,
    AppState,
    Counterparty,
    ExpectedFlow,
    Feed,
    ReceiptHistory,
    Setting,
    UnscheduledDay,
    User,
)
from app.models.reference import LOADED, MADE_UP
from app.reference_cache import reference_cache

# Cleared by a reset. Users, settings, feedback and trained models are kept.
DAY_TABLES = ("investigation", "outcome", "case_event", "case_payment",
              "proposal_result", "proposal", "plan_case", "plan", "decision_card", "case", "match",
              "bank_message", "payment_instruction", "movement_change", "movement", "expected_flow", "event",
              "account_day", "statement", "source_file",
              "forecast", "sim_event", "app_state")


def seed_reference(session: Session) -> bool:
    """Returns False when the made-up bank already exists."""
    if session.scalar(select(func.count(User.id))):
        return False
    random, today, now = np.random.default_rng(11), local_today(), real_now()
    password = hash_password(get_settings().demo_password)
    session.add_all(User(username=u, name=n, role=r, password_hash=password) for u, n, r in PEOPLE)
    feeds = {code: Feed(code=code, name=name, limit_minutes=limit, last_heartbeat=now, state="healthy")
             for code, name, limit in FEEDS}
    session.add_all(feeds.values())
    session.flush()
    accounts = [Account(code=code, name=name, correspondent=bank, currency="USD", opening_balance=opening,
                        has_unscheduled=unscheduled, feed_id=feeds[feed].id)
                for code, name, bank, opening, unscheduled, feed in ACCOUNTS]
    parties = [Counterparty(name=p.name, group_name=p.group, clearing_agent=p.agent,
                            tolerance_minutes=p.tolerance) for p in PARTIES]
    session.add_all(accounts + parties)
    session.flush()
    for party, row in zip(PARTIES, parties, strict=True):
        for number, delay in enumerate(past_delays(party, random)):
            due = at_local(today - timedelta(days=90 - number), "13:00")
            session.add(ReceiptHistory(counterparty_id=row.id, due_at=due, delay_minutes=delay,
                                       amount=int(random.integers(5, 80)) * 100_000, source="synthetic"))
    for account in accounts:
        if account.has_unscheduled:
            session.add_all(UnscheduledDay(account_id=account.id, day=day, slots=slots)
                            for day, slots in past_unscheduled(today, random))
    session.add_all(Setting(key=s.key, version=1, value=s.default, set_by="Setup",
                            approved_by="Setup", valid_from=now) for s in CATALOGUE.values())
    session.flush()
    return True


OUR_BANK = "Our bank"  # funding between our own accounts


def seed_live(session: Session) -> bool:
    """A live system starts with its settings and its clock, and with nothing else. Returns False when it exists."""
    if session.scalar(select(AppState.key).where(AppState.key == "clock")):
        return False
    now = real_now()
    session.add(Counterparty(name=OUR_BANK, group_name="own accounts", clearing_agent=OUR_BANK, tolerance_minutes=5,
                             source=LOADED))
    session.add(AppState(key="clock", value={"now": now.isoformat(), "running": True, "speed": 1,
                                             "started": now.isoformat()}))
    session.add(AppState(key=PLANNER, value={"on": False}))
    session.add(AppState(key="broken_feeds", value={"codes": []}))
    session.flush()
    return True


def add_new_people(session: Session) -> None:
    """A newer CLEM can bring a new demo person. They get the password that the others already have."""
    known = {u.username: u for u in session.scalars(select(User).where(User.email.is_(None)))}
    session.add_all(User(username=u, name=n, role=r, password_hash=next(iter(known.values())).password_hash)
                    for u, n, r in PEOPLE if known and u not in known)
    session.flush()


def add_new_settings(session: Session) -> None:
    """A newer CLEM can bring a new setting. An older database gets its usual value here."""
    known = set(session.scalars(select(Setting.key)))
    session.add_all(Setting(key=s.key, version=1, value=s.default, set_by="Setup", approved_by="Setup",
                            valid_from=real_now()) for s in CATALOGUE.values() if s.key not in known)


def start_day(session: Session, name: str = "usual") -> None:
    """Clear the last demo day and plan a new one, one of day_plan.DEMO_DAYS. The caller then moves the clock."""
    # Approved accounts and past history point at the files that brought them, so those files stay.
    tables = ", ".join(f'{SCHEMA}."{name}"' for name in DAY_TABLES if name != "source_file")
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
    session.execute(text(f"DELETE FROM {SCHEMA}.quarantine_row WHERE file_id IN "
                         f"(SELECT id FROM {SCHEMA}.source_file WHERE NOT kept)"))
    session.execute(text(f"DELETE FROM {SCHEMA}.source_file WHERE NOT kept"))
    session.expire_all()
    # What happened on an earlier demo day must not change today's worked example.
    session.execute(text(f"DELETE FROM {SCHEMA}.receipt_history WHERE source = 'observed'"))
    usual = {p.name: p.tolerance for p in PARTIES}
    for party in session.scalars(select(Counterparty)):
        party.tolerance_minutes = usual.get(party.name, party.tolerance_minutes)
    session.flush()
    day = local_today()
    first = {code: opening for code, _, _, opening, _, _ in ACCOUNTS}
    for account in session.scalars(select(Account).where(Account.source == MADE_UP)):
        account.opening_balance_date = day  # a loaded account keeps the date that its bank gave
        account.opening_balance = Decimal(first.get(account.code, account.opening_balance))
    session.flush()
    reference_cache.changed(session)
    reference = reference_cache.get(session)

    opening = at_local(day, "08:00")
    for feed in session.scalars(select(Feed)):
        feed.last_heartbeat, feed.state = opening, "healthy"
    session.add_all(save_events(session, reference, load_ids(session), set(), [
        NormalEvent("treasury plan", f"PLAN-{row['reference']}", "expected_flow", opening, row)
        for row in expected_events(day, name)], opening))
    ids = load_ids(session)  # after the plan of the day has its numbers
    for account in reference.accounts.values():
        session.add_all(payments_for(session, account, business_date(account, opening),
                                     lambda: ids.next(ExpectedFlow)))
    session.add_all(planned_events(day, today_unscheduled(np.random.default_rng(5)), name))
    session.add(AppState(key="clock", value={"now": opening.isoformat(), "running": False, "speed": 1,
                                             "started": real_now().isoformat()}))
    decides = current_settings(session).get("account_plan")
    session.add(AppState(key=PLANNER, value={"on": bool(decides and decides.value) or name == "two_late"}))
    session.add(AppState(key="broken_feeds", value={"codes": []}))
    session.flush()
