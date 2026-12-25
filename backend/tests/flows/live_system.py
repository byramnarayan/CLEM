"""A live system for tests: an empty database of the kind "live", and a real clock that the test holds in its hand."""
import sys
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api.deps import login_guard
from app.core.clock import at_local, zone
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.security import hash_password
from app.main import app
from app.models import Account, Case, User
from app.reference_cache import reference_cache
from app.setup import prepare
from app.worker.engine import changing, look_now
from tests.flows.test_reliable_cash import balance, camt, entry

PASSWORD = "river stone maple"
PEOPLE = (("anna", "analyst"), ("tara", "treasurer"), ("carl", "checker"), ("sven", "senior"), ("sara", "senior"),
          ("dora", "data_owner"), ("mona", "model_owner"), ("adam", "admin"))
ACCOUNT, SECOND = "OPS-1", "RESERVE-1"
M = 1_000_000


class Live:
    def __init__(self, monkeypatch, start: str = "2027-03-01 09:00") -> None:
        chosen = get_settings()
        for name, value in (("clem_kind", "live"), ("demo_mode", False), ("cookie_secure", True),
                            ("session_secret", "s" * 40)):
            monkeypatch.setattr(chosen, name, value)
        self._now = self.moment(start)
        for name, module in list(sys.modules.items()):
            if name.startswith("app.") and hasattr(module, "real_now"):
                monkeypatch.setattr(module, "real_now", lambda: self._now)
        login_guard._wrong.clear()
        with session_scope() as session:
            session.execute(text("DROP SCHEMA IF EXISTS clem CASCADE"))
        reference_cache.clear()
        prepare()
        password = hash_password(PASSWORD)
        with changing() as session:
            session.add_all(User(username=n, name=f"{n.title()} Test", email=f"{n}@example.com", role=r,
                                 password_hash=password) for n, r in PEOPLE)
            reference_cache.changed(session)
        self._webs: dict[str, TestClient] = {}

    @staticmethod
    def moment(words: str) -> datetime:
        day, clock = words.split()
        return at_local(datetime.strptime(day, "%Y-%m-%d").date(), clock)

    @property
    def day(self) -> str:
        return self._now.astimezone(zone()).date().isoformat()

    def at(self, words: str, look: bool = True) -> "Live":
        """The real time goes on to this moment. CLEM looks once then, unless it is off."""
        self._now = self.moment(words if " " in words else f"{self.day} {words}")
        if look:
            assert look_now("test")
        return self

    def web(self, who: str) -> TestClient:
        if who not in self._webs:
            made = TestClient(app, base_url="https://testserver")
            said = made.post("/api/auth/login", json={"username": f"{who}@example.com", "password": PASSWORD})
            assert said.is_success, said.text
            self._webs[who] = made
        return self._webs[who]

    def get(self, address: str, who: str = "anna", **params):
        answer = self.web(who).get(f"/api{address}", params=params)
        assert answer.is_success, answer.text
        return answer.json()

    def post(self, address: str, body: dict, who: str):
        return self.web(who).post(f"/api{address}", json=body)

    def load(self, kind: str, *rows: dict, who: str = "dora"):
        names = list(dict.fromkeys(name for row in rows for name in row))
        data = "\n".join([",".join(names), *(",".join(f'"{r.get(n, "")}"' for n in names) for r in rows)])
        answer = self.web(who).post("/api/uploads/load", content=data.encode(), params={
            "kind": kind, "number_format": "1,234.56", "name": f"{kind}.csv"})
        assert answer.is_success, answer.text
        return answer.json()

    def approve(self, who: str = "sven") -> None:
        waiting = [c["id"] for c in self.get("/settings/reference", who)["changes"] if c["status"] == "pending"]
        answer = self.post("/settings/reference/answer", {"ids": waiting, "approve": True, "reason": ""}, who)
        assert answer.is_success, answer.text

    def account(self, code: str = ACCOUNT, opening: int = 10 * M, **more) -> None:
        bank = {"name": "Kestrel Bank", "group": "large banks", "tolerance_minutes": "15"}
        self.load("banks", bank)
        self.load("accounts", {"code": code, "name": code.title(), "bank": "Kestrel Bank", "currency": "USD",
                               "opening_balance": opening, "opening_balance_date": self.day,
                               "permitted_use": "any use", "calendar": "IN", **more})
        self.approve()

    def plan(self, reference: str, direction: str, amount: int, time: str, day: str | None = None, **more) -> dict:
        return self.load("expected_flows", {
            "reference": reference, "account": ACCOUNT, "counterparty": "Kestrel Bank", "direction": direction,
            "kind": "FX settlement", "amount": amount, "currency": "USD", "date": day or self.day, "time": time,
            **more})

    def statement(self, number: str, day: str, *entries: str, opening: int, closing: int, account: str = ACCOUNT):
        body = camt(number, balance("OPBD", opening, day), balance("CLBD", closing, day), *entries, kind="camt.053",
                    account=account)
        answer = self.post("/bank-files", {"format": "camt.053", "source": "Kestrel", "text": body}, "dora")
        assert answer.is_success, answer.text

    def entry(self, reference: str, amount: int, side: str = "in", day: str | None = None, at: str = "12:00") -> str:
        date = datetime.strptime(day or self.day, "%Y-%m-%d").date()
        return entry(date, f"SVC-{reference}", amount, "CRDT" if side == "in" else "DBIT", reference=reference,
                     at=at).replace("Marlow Savings", "Kestrel Bank")

    def position(self, code: str = ACCOUNT) -> dict:
        found = next(a for a in self.get("/position")["accounts"] if a["code"] == code)
        f = found["figures"]
        assert round(f["bank_balance"] - f["usable"] - f["under_review"] + f["held_debits"], 2) == 0, f
        return found

    def rows(self, table, *where) -> list:
        with session_scope() as session:
            return list(session.scalars(select(table).where(*where).order_by(table.id)))

    def cases(self, kind: str) -> list[Case]:
        return self.rows(Case, Case.type == kind)

    def days(self, code: str = ACCOUNT) -> list:
        from app.models import AccountDay
        number = self.rows(Account, Account.code == code)[0].id
        return self.rows(AccountDay, AccountDay.account_id == number)

    def later(self, **gap) -> datetime:
        return self._now + timedelta(**gap)

    def checks_pass(self) -> None:
        found = self.get("/checks")
        assert all(c["state"] != "wrong" and not c.get("wrong") for c in found["checks"]), found
