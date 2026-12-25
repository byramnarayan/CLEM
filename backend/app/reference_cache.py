"""Data that rarely changes, kept in memory so the database is asked less often."""
import threading
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AppState, Counterparty, ReceiptHistory, UnscheduledDay, User

MARK = "reference_mark"  # it changes together with the data below


@dataclass
class Reference:
    users: dict[int, User]
    accounts: dict[int, Account]
    parties: dict[int, Counterparty]
    delays: dict[int, list[int]]  # past delays in minutes, for each counterparty
    unscheduled: dict[int, list[list[float]]]  # past days, for each account

    def __post_init__(self) -> None:
        self.account_by_code = {a.code: a for a in self.accounts.values()}
        self.party_by_name = {p.name: p for p in self.parties.values()}

    def first_user(self, role: str) -> User:
        return next(u for u in self.users.values() if u.role == role)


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
        delays: dict[int, list[int]] = {}
        rows = select(ReceiptHistory.counterparty_id, ReceiptHistory.delay_minutes).order_by(
            ReceiptHistory.id)
        for party_id, delay in session.execute(rows):
            delays.setdefault(party_id, []).append(delay)
        unscheduled: dict[int, list[list[float]]] = {}
        for day in session.scalars(select(UnscheduledDay).order_by(UnscheduledDay.day)):
            unscheduled.setdefault(day.account_id, []).append(day.slots)

        def by_id(table):
            return {row.id: row for row in session.scalars(select(table).order_by(table.id))}

        reference = Reference(by_id(User), by_id(Account), by_id(Counterparty), delays, unscheduled)
        for group in (reference.users, reference.accounts, reference.parties):
            for row in group.values():
                session.expunge(row)
        return reference


reference_cache = ReferenceCache()
