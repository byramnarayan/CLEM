"""Data that rarely changes, kept in memory so the database is asked less often."""
import threading
from dataclasses import dataclass, field
from datetime import date
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.estimates.services.covariates import Knowledge
from app.core.names import clean_name
from app.models import (
    Account,
    AppState,
    Calendar,
    Counterparty,
    CounterpartyAlias,
    CovariateTest,
    PayDays,
    ReceiptHistory,
    ReferenceChange,
    RepeatingPayment,
    UnscheduledDay,
    User,
)
from app.models.reference import LOADED, MADE_UP

REAL = "real"
ENOUGH_CASES = 10  # with fewer past receipts, your own similar banks say too little
ENOUGH_DAYS = 5  # with fewer past days there is no forecast
MARK = "reference_mark"  # it changes together with the data below


@dataclass
class Reference:
    users: dict[int, User]
    accounts: dict[int, Account]
    parties: dict[int, Counterparty]
    delays: dict[int, list[int]]  # past delays in minutes, for each counterparty
    unscheduled: dict[int, list[list[float]]]  # past days, for each account
    aliases: dict[str, tuple[int, str]] = field(default_factory=dict)  # clean alias: its bank, and the text
    waiting: frozenset[tuple[str, str]] = frozenset()  # new accounts and banks that no second person agreed on yet
    real_delays: frozenset[int] = frozenset()  # the counterparties whose past receipts are yours
    real_days: frozenset[int] = frozenset()  # the accounts whose past days are yours
    made_up_delays: dict[int, list[int]] | None = None  # the history of the demo bank
    dates: dict[int, list[date]] = field(default_factory=dict)  # of the past days above
    knowledge: Knowledge = field(default_factory=Knowledge)
    with_covariates: frozenset[int] = frozenset()  # the accounts whose forecast uses it, because two people agreed

    def __post_init__(self) -> None:
        self.account_by_code = {a.code: a for a in self.accounts.values()}
        self.party_by_name = {p.name: p for p in self.parties.values()}
        self._by_clean_name = {clean: number for clean, (number, _) in self.aliases.items()}
        self._by_clean_name |= {clean_name(p.name): p.id for p in self.parties.values()}

    def party(self, name: str | None) -> Counterparty | None:
        """The bank with this name or alias. A name that only looks alike is never guessed."""
        return self.party_by_name.get(name or "") or self.parties.get(self._by_clean_name.get(clean_name(name)))

    def similar_delays(self, party: Counterparty) -> tuple[list[int], str]:
        """Past delays of the same group, and where they come from. Real and made-up history are never mixed."""
        group = [p.id for p in self.parties.values() if p.group_name == party.group_name]
        real = [d for number in group if number in self.real_delays for d in self.delays.get(number, [])]
        if party.id in self.real_delays and len(real) >= ENOUGH_CASES:
            return real, REAL
        made_up = self.delays if self.made_up_delays is None else self.made_up_delays
        return [d for number in group for d in made_up.get(number, [])], MADE_UP

    def delays_from(self, party_id: int) -> str:
        return REAL if party_id in self.real_delays else MADE_UP

    def days_from(self, account_id: int) -> str:
        return REAL if account_id in self.real_days else MADE_UP

    def people_with(self, role: str) -> list[User]:
        """Everybody who has this role and can sign in. When nobody has it, the seniors do the work."""
        active = [u for u in self.users.values() if u.active]
        return [u for u in active if u.role == role] or [u for u in active if u.role == "senior"]


class ReferenceCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._value: Reference | None = None
        self._mark: str | None = None

    @property
    def ready(self) -> Reference | None:
        return self._value

    def clear(self) -> None:
        with self._lock:
            self._value = None

    def changed(self, session: Session) -> None:
        """Call this in the transaction that changes the data. Every other backend then reads it again."""
        session.merge(AppState(key=MARK, value={"mark": uuid4().hex}))
        self.clear()

    def get(self, session: Session) -> Reference:
        saved = session.scalar(select(AppState.value["mark"].astext).where(AppState.key == MARK))
        with self._lock:
            if self._value is None or saved != self._mark:
                self._value, self._mark = self._load(session), saved
            return self._value

    @staticmethod
    def _load(session: Session) -> Reference:
        def by_id(table):
            return {row.id: row for row in session.scalars(select(table).order_by(table.id))}

        users, accounts, parties = by_id(User), by_id(Account), by_id(Counterparty)
        delays, made_up, real_delays = _past_delays(session, parties)
        unscheduled, dates, real_days = _past_days(session)
        calendars = tuple(session.scalars(select(Calendar).order_by(Calendar.id)))
        pay_days = tuple((p.known_on, tuple(p.days)) for p in session.scalars(select(PayDays).order_by(PayDays.id)))
        decided = {t.account_id: t.decision for t in session.scalars(select(CovariateTest).where(
            CovariateTest.decision.in_(("on", "off"))).order_by(CovariateTest.id))}
        aliases = session.scalars(select(CounterpartyAlias))
        waiting = session.execute(select(ReferenceChange.kind, ReferenceChange.key)
                                  .where(ReferenceChange.status == "pending"))
        reference = Reference(
            users, accounts, parties, delays, unscheduled, {a.clean: (a.counterparty_id, a.alias) for a in aliases},
            frozenset((kind, key) for kind, key in waiting), real_delays, real_days, made_up,
            dates, Knowledge(calendars, pay_days), frozenset(k for k, v in decided.items() if v == "on"))
        for row in calendars:
            session.expunge(row)
        for group in (users, accounts, parties):
            for row in group.values():
                session.expunge(row)
        return reference


def _past_delays(session: Session, parties: dict[int, Counterparty]) -> tuple[dict, dict, frozenset[int]]:
    """Your own history takes the place of the made-up history of that bank, and of no other bank."""
    loaded: dict[int, list[int]] = {}
    seen: dict[int, list[int]] = {}
    for party_id, delay, source in session.execute(
            select(ReceiptHistory.counterparty_id, ReceiptHistory.delay_minutes, ReceiptHistory.source)
            .order_by(ReceiptHistory.id)):
        (loaded if source == LOADED else seen).setdefault(party_id, []).append(delay)
    yours = {p.id for p in parties.values() if p.source == LOADED}
    made_up = {number: found for number, found in seen.items() if number not in yours}
    # What CLEM sees on a demo day comes from the simulated bank, so for a demo bank it never counts as real.
    real = {number: loaded.get(number, []) + (seen.get(number, []) if number in yours else [])
            for number in yours | set(loaded)}
    return made_up | {k: v for k, v in real.items() if v}, made_up, frozenset(k for k, v in real.items() if v)


def _planned_now(session: Session) -> dict[tuple[int, str, int], float]:
    """The parts of the past that a repeating payout has planned since then, see clean_history.py."""
    found: dict[tuple[int, str, int], float] = {}
    for account_id, cleaned in session.execute(select(RepeatingPayment.account_id, RepeatingPayment.cleaned)):
        for part in cleaned:
            key = (account_id, part["day"], part["slot"])
            found[key] = found.get(key, 0.0) + part["amount"]
    return found


def _past_days(session: Session) -> tuple[dict[int, list[list[float]]], dict[int, list[date]], frozenset[int]]:
    made_up: dict[int, list[tuple[date, list[float]]]] = {}
    real: dict[int, list[tuple[date, list[float]]]] = {}
    planned = _planned_now(session)
    rows = list(session.scalars(select(UnscheduledDay).order_by(UnscheduledDay.day)))
    loaded = {(d.account_id, d.day) for d in rows if d.source == LOADED}
    for day in rows:
        if day.source not in (LOADED, MADE_UP) and (day.account_id, day.day) in loaded:
            continue
        slots = [(value or 0.0) - planned.get((day.account_id, day.day.isoformat(), n), 0.0)
                 for n, value in enumerate(day.slots)]
        # A day that CLEM saw itself is as real as a loaded one. When both exist, the loaded one counts.
        (made_up if day.source == MADE_UP else real).setdefault(day.account_id, []).append((day.day, slots))
    enough = {number: days for number, days in real.items() if len(days) >= ENOUGH_DAYS or number not in made_up}
    found = made_up | enough
    return ({number: [slots for _, slots in days] for number, days in found.items()},
            {number: [on for on, _ in days] for number, days in found.items()}, frozenset(enough))


reference_cache = ReferenceCache()
