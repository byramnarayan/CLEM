"""Phase 6, realistic input: your own accounts, banks, names and history, and a waiting room for rows with a mistake."""
import io
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app import setup
from app.api.v1.agent.services.masking import full_mask
from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.core.clock import zone
from app.core.database import session_scope
from app.core.names import clean_name
from app.models import (
    Account,
    Calendar,
    Case,
    Counterparty,
    ExpectedFlow,
    Match,
    Movement,
    QuarantineRow,
    ReceiptHistory,
    ReferenceChange,
    SourceFile,
)
from app.reference_cache import reference_cache
from app.setup import new_demo_day
from app.worker.day import Day
from app.worker.engine import changing, read_clock
from tests.flows.conftest import forget_own_data
from tests.flows.test_api import client, sign_in  # noqa: F401

NEW = "EUR-STYLE-USD-9"
BANK = {"name": "Lakeside Bank", "group": "regional banks", "agent": "Atlas Clearing", "tolerance_minutes": "15"}
ALIASES = ({"alias": "LAKESIDE BK", "bank": "Lakeside Bank"}, {"alias": "KESTREL BK", "bank": "Kestrel Bank"})


class Web:
    """Uses only the web addresses, as a person does on the screen."""

    def __init__(self, web, demo) -> None:
        self.web, self.demo = web, demo
        self.today = demo.at("12:00").astimezone(zone()).date()

    def load(self, kind: str, *rows: dict, who: str = "dataowner", check: bool = False, name: str = "") -> dict:
        sent = self.send(kind, *rows, who=who, check=check, name=name)
        assert sent.status_code == 200, sent.text
        return sent.json()

    def send(self, kind: str, *rows: dict, who: str = "dataowner", check: bool = False, name: str = ""):
        names = [c.name for c in KINDS[kind]]
        data = "\n".join([",".join(names), *(",".join(f'"{r.get(n, "")}"' for n in names) for r in rows)])
        return self.raw(kind, data.encode(), who, check, name or f"{kind}.csv")

    def raw(self, kind: str, data: bytes, who: str = "dataowner", check: bool = False, name: str = "a.csv"):
        sign_in(self.web, who)
        return self.web.post(f"/api/uploads/{'check' if check else 'load'}", content=data,
                             params={"kind": kind, "number_format": "1,234.56", "name": name})

    def get(self, address: str, who: str = "analyst", **params) -> dict:
        sign_in(self.web, who)
        return self.web.get(f"/api{address}", params=params).json()

    def post(self, address: str, body: dict, who: str):
        sign_in(self.web, who)
        return self.web.post(f"/api{address}", json=body)

    def approve(self, who: str = "senior", approve: bool = True, reason: str = ""):
        ids = [c["id"] for c in self.get("/settings/reference")["changes"] if c["status"] == "pending"]
        return self.post("/settings/reference/answer", {"ids": ids, "approve": approve, "reason": reason}, who)

    def own_bank(self, **account) -> None:
        self.load("banks", BANK)
        self.load("aliases", *ALIASES)
        self.load("accounts", self.account(**account))
        assert self.approve().status_code == 200

    def account(self, **changes) -> dict:
        return {"code": NEW, "name": "USD Lakeside", "bank": "Lakeside Bank", "currency": "USD",
                "opening_balance": "1,000,000.00", "opening_balance_date": self.today,
                "minimum_balance": "0"} | changes

    def flow(self, reference: str, **changes) -> dict:
        return {"reference": reference, "account": NEW, "counterparty": "Lakeside Bank", "direction": "in",
                "kind": "Trade", "amount": "100,000.00", "currency": "USD", "date": self.today,
                "time": "14:00"} | changes

    def move(self, number: str, reference: str, **changes) -> dict:
        return {"bank_reference": number, "reference": reference, "account": NEW, "counterparty": "Lakeside Bank",
                "direction": "in", "amount": "100,000.00", "currency": "USD", "date": self.today,
                "time": "12:20"} | changes

    def position(self, code: str = NEW) -> dict | None:
        return next((a for a in self.get("/position")["accounts"] if a["code"] == code), None)

    def balances(self) -> dict:
        return {a["code"]: a["balance"] for a in self.get("/position")["accounts"]}

    def waiting(self, **params) -> list[dict]:
        return self.get("/uploads/quarantine", **params)["rows"]


@pytest.fixture
def own(client, demo) -> Web:  # noqa: F811
    demo.go("12:30")
    return Web(client, demo)


def today_picture() -> Day:
    with session_scope() as session:
        now = read_clock(session)["now"]
    return Day(None, now)


# --- accounts, banks and aliases ---


def test_94_a_new_account_is_not_used_before_a_second_person_agrees(own):
    before = own.balances()
    own.load("banks", BANK)
    checked = own.load("accounts", own.account(), check=True)
    assert (checked["saved"], checked["new"], checked["waits_for_approval"]) == (False, 1, 1)
    assert own.load("accounts", own.account())["waits_for_approval"] == 1
    shown = own.get("/settings/reference")
    assert [(a["key"], a["status"]) for a in shown["accounts"] if a["source"] == "yours"] == [(NEW, "not approved")]
    assert own.balances() == before and not own.demo.rows(Account, Account.code == NEW)
    # A plan row for it waits. It does not make the account usable.
    row = own.load("expected_flows", own.flow("P-1", counterparty="Kestrel Bank"))
    assert (row["new"], row["quarantined"]) == (0, 1) and "senior approves" in row["problems"][0]["fix"]
    assert own.approve().status_code == 200
    assert own.position()["balance"] == 1_000_000 and own.balances() == before | {NEW: 1_000_000.0}


def test_95_the_same_file_twice_changes_nothing(own):
    own.load("banks", BANK)
    for expected in ((1, 0), (0, 1)):
        answer = own.load("accounts", own.account())
        assert (answer["new"], answer["already_known"]) == expected
    own.approve()
    answer = own.load("accounts", own.account())
    assert (answer["new"], answer["already_known"]) == (0, 1)
    assert len(own.demo.rows(ReferenceChange, ReferenceChange.kind == "accounts")) == 1
    assert len(own.demo.rows(SourceFile, SourceFile.name == "accounts.csv")) == 1


def test_96_the_same_alias_for_two_banks_is_refused(own):
    two = own.load("aliases", {"alias": "KB", "bank": "Kestrel Bank"}, {"alias": "k.b.", "bank": "Juniper Bank"})
    one = own.load("aliases", {"alias": "KB", "bank": "Kestrel Bank"}, {"alias": "kb", "bank": "Juniper Bank"})
    assert two["saved"]  # "k b" is another text, and nobody said that it means the same
    assert not one["saved"] and "Row 2 already has this" in one["problems"][-1]["fix"]
    again = own.load("aliases", {"alias": "KB", "bank": "Juniper Bank"})
    assert not again["saved"] and "already means Kestrel Bank" in again["problems"][0]["fix"]
    own.approve()
    again = own.load("aliases", {"alias": "kb", "bank": "Juniper Bank"})
    assert not again["saved"] and "already means Kestrel Bank" in again["problems"][0]["fix"]


def test_97_an_account_in_another_currency_is_refused(own):
    own.load("banks", BANK)
    answer = own.load("accounts", own.account(currency="EUR"))
    assert not answer["saved"] and answer["problems"][0]["column"] == "currency"
    assert "USD accounts only" in answer["problems"][0]["fix"]


def test_every_mistake_in_a_reference_file_is_listed_and_nothing_is_saved(own):
    bad = own.account(bank="Nowhere", opening_balance="12.345", calendar="MARS", permitted_use="party",
                      opening_balance_date=own.today + timedelta(days=9), code="CLEM-1")
    answer = own.load("accounts", own.account(bank="Kestrel Bank"), bad)
    assert {(p["row"], p["column"]) for p in answer["problems"]} == {
        (3, c) for c in ("bank", "opening_balance", "calendar", "permitted_use", "opening_balance_date", "code")}
    assert not answer["saved"] and not own.demo.rows(ReferenceChange)


def test_98_the_person_who_loaded_it_cannot_approve_it(own):
    own.load("banks", BANK, who="senior")
    refused = own.approve("senior")
    assert refused.status_code == 403 and "another person" in refused.json()["message"]
    assert own.approve("checker").status_code == 403
    with pytest.raises(IntegrityError), session_scope() as session:  # the database itself refuses it as well
        session.execute(text("UPDATE clem.reference_change SET status = 'approved', decided_by_id = proposed_by_id"))


def test_a_new_opening_balance_is_a_new_version_and_the_history_stays(own):
    own.own_bank()
    own.load("accounts", own.account(opening_balance="2,000,000.00"))
    assert own.position()["balance"] == 1_000_000
    changed = own.load("accounts", own.account(opening_balance="3,000,000.00"))
    assert not changed["saved"] and "waits for a senior" in changed["problems"][0]["fix"]
    own.approve()
    assert own.position()["balance"] == 2_000_000
    rows = own.demo.rows(ReferenceChange, ReferenceChange.kind == "accounts")
    assert [(r.version, r.new["opening_balance"], r.status) for r in rows] == [
        (1, "1000000.00", "approved"), (2, "2000000.00", "approved")]
    assert rows[1].old["opening_balance"] == "1000000.00"
    for change in ("UPDATE clem.reference_change SET reason = 'x'", "DELETE FROM clem.reference_change"):
        with pytest.raises(DBAPIError, match="cannot be changed"), session_scope() as session:
            session.execute(text(change))


def test_a_rejected_account_is_never_used_and_needs_a_reason(own):
    own.load("banks", BANK)
    assert own.approve(approve=False).status_code == 400
    assert own.approve(approve=False, reason="not our bank").status_code == 200
    assert not own.demo.rows(Counterparty, Counterparty.name == "Lakeside Bank")
    assert own.load("banks", BANK)["new"] == 1  # it can be loaded again, as a new version


def test_one_account_can_be_added_on_the_screen(own):
    row = {k: str(v) for k, v in own.account(bank="Kestrel Bank", currency="EUR").items()}
    wrong = own.post("/settings/reference", {"kind": "accounts", "values": row}, "dataowner")
    assert wrong.status_code == 400 and [p["column"] for p in wrong.json()["problems"]] == ["currency"]
    right = own.post("/settings/reference", {"kind": "accounts", "values": row | {"currency": "USD"}}, "dataowner")
    assert right.json()["waits_for_approval"] == 1
    assert own.post("/settings/reference", {"kind": "banks", "values": BANK}, "treasurer").status_code == 403


def test_106_a_treasurer_and_a_checker_cannot_load_or_answer(own):
    own.load("expected_flows", own.flow("Q", account="NOSTRO-USD-1", counterparty="X"))
    number = own.waiting()[0]["id"]
    for who in ("treasurer", "checker"):
        assert own.send("accounts", own.account(), who=who).status_code == 403
        assert own.post(f"/uploads/quarantine/{number}/fix", {"values": {}}, who).status_code == 403
        assert own.post("/uploads/quarantine/dismiss", {"ids": [number], "reason": "no"}, who).status_code == 403


# --- quarantine ---


def test_38_and_99_good_rows_load_and_bad_rows_wait(own):
    own.own_bank()
    answer = own.load("expected_flows", own.flow("G-1"), own.flow("B-1", counterparty="Nowhere Bank"), own.flow("G-2"),
                      own.flow("B-2", amount="12x"), own.flow("G-3", direction="out", time="16:00"))
    assert (answer["saved"], answer["new"], answer["quarantined"]) == (True, 3, 2)
    assert [f.reference for f in own.demo.rows(ExpectedFlow, ExpectedFlow.reference.like("%-_"))
            if f.reference[0] in "GB"] == ["G-1", "G-2", "G-3"]
    assert own.position()["missing_rows"] == {"plan": 2, "movements": 0, "total": 2}
    rows = own.waiting()
    assert [(r["line"], r["file"], r["problems"][0]["column"], r["problems"][0]["value"]) for r in rows] == [
        (3, "expected_flows.csv", "counterparty", "Nowhere Bank"), (5, "expected_flows.csv", "amount", "12x")]
    file = own.demo.rows(SourceFile, SourceFile.name == "expected_flows.csv")[0]
    assert (file.rows_read, file.rows_loaded, file.rows_quarantined, file.loaded_by) == (5, 3, 2, "Dev Kulkarni")
    own.load("expected_flows", own.flow("G-1"), own.flow("B-1", counterparty="Nowhere Bank"), own.flow("G-2"),
             own.flow("B-2", amount="12x"), own.flow("G-3", direction="out", time="16:00"))
    assert len(own.demo.rows(QuarantineRow)) == 2  # the same file again changes nothing


def test_100_a_quarantined_movement_never_counts_matches_or_opens_a_case(own):
    own.own_bank()
    own.load("expected_flows", own.flow("R-1", time="15:00"))
    cases, before = len(own.demo.rows(Case)), own.position()["figures"]
    own.load("bank_movements", own.move("M-1", "R-1", amount="100000.005"))
    assert own.position()["figures"] == before
    assert (len(own.demo.rows(Case)), own.demo.flow("R-1").status) == (cases, "open")
    assert not own.demo.rows(Movement, Movement.reference == "R-1") and not own.demo.rows(
        Match, Match.expected_id == own.demo.flow("R-1").id)
    assert own.position()["missing_rows"]["movements"] == 1


def test_101_a_corrected_row_clears_the_entry_and_the_flag(own):
    own.own_bank()
    own.load("expected_flows", own.flow("C-1", amount="x"), own.flow("C-2", amount="y"), own.flow("C-3"))
    answer = own.load("expected_flows", own.flow("C-1"), name="fixed.csv")
    assert (answer["new"], answer["cleared"]) == (1, 1) and own.position()["missing_rows"]["total"] == 1
    left = own.waiting()[0]
    values = {v["column"]: v["value"] for v in left["values"]}
    wrong = own.post(f"/uploads/quarantine/{left['id']}/fix", {"values": values | {"amount": "z"}}, "analyst").json()
    assert not wrong["saved"] and wrong["problems"][0]["column"] == "amount"
    right = own.post(f"/uploads/quarantine/{left['id']}/fix", {"values": values | {"amount": "5"}}, "analyst").json()
    assert right["saved"] and own.position()["missing_rows"]["total"] == 0
    assert own.demo.flow("C-2").amount == 5
    old = {r["values"][0]["value"]: r["answered_by"] for r in own.waiting(state="corrected")}
    assert old == {"C-1": "Dev Kulkarni", "C-2": "Asha Menon"}
    again = own.post(f"/uploads/quarantine/{left['id']}/fix", {"values": values}, "analyst")
    assert again.status_code == 409


def test_102_only_the_account_of_the_row_is_incomplete(own):
    own.own_bank()
    own.load("expected_flows", own.flow("N-1"), own.flow("N-2", account="NOSTRO-USD-1", amount="x"))
    assert {a["code"]: a["missing_rows"]["total"] for a in own.get("/position")["accounts"]} == {
        NEW: 0, "NOSTRO-USD-1": 1, "OPS-USD-1": 0, "CUSTODY-USD-1": 0}
    # Nobody can tell where a row without a known account belongs, so every account of that file is marked.
    own.load("expected_flows", own.flow("N-3"), own.flow("N-4", account="TYPO"), name="b.csv")
    assert own.position()["missing_rows"]["total"] == 1 and own.position("OPS-USD-1")["missing_rows"]["total"] == 0


def test_a_dismissed_row_needs_a_reason_and_stays_recorded(own):
    own.load("expected_flows", own.flow("D-1", account="NOSTRO-USD-1", amount="x"))
    number = own.waiting()[0]["id"]
    assert own.post("/uploads/quarantine/dismiss", {"ids": [number], "reason": ""}, "analyst").status_code == 400
    said = {"ids": [number], "reason": "test row"}
    assert own.post("/uploads/quarantine/dismiss", said, "analyst").status_code == 200
    assert not own.waiting() and own.position("NOSTRO-USD-1")["missing_rows"]["total"] == 0
    row = own.waiting(state="dismissed")[0]
    assert (row["reason"], row["answered_by"]) == ("test row", "Asha Menon")


def test_107_a_reference_of_clem_and_funding_go_to_quarantine(own):
    usual = {"account": "NOSTRO-USD-1", "counterparty": "Kestrel Bank"}
    own.load("expected_flows", own.flow("OK-1", **usual), own.flow("CLEM-9-FUND", **usual),
             own.flow("F-1", kind="funding", **usual))
    assert [(r["problems"][0]["column"], r["problems"][0]["value"]) for r in own.waiting()] == [
        ("reference", "CLEM-9-FUND"), ("kind", "funding")]
    assert not own.demo.rows(ExpectedFlow, ExpectedFlow.reference == "CLEM-9-FUND")


def test_nobody_may_accept_the_risk_while_bank_movements_wait(own):
    def wait_option() -> dict:
        own.demo.go("13:30")
        card = next(own.demo.card(c) for c in own.demo.cases("late_receipt") if "Kestrel" in c.title)
        return next(o for o in card.result["options"] if o["id"] == "wait")

    assert wait_option()["available"]
    own.load("expected_flows", own.flow("P-9", account="NOSTRO-USD-1", amount="x"))
    assert wait_option()["available"]  # a plan row hides no money that moved
    own.load("bank_movements", own.move("P-10", "P-10", account="NOSTRO-USD-1", amount="x"))
    option = wait_option()
    assert not option["available"] and "wait in quarantine" in option["why_not"]
    checks = {c["key"]: c for c in own.get("/checks")["checks"]}
    assert checks["balances"]["state"] == "not_checked"


def test_excel_dates_and_numbers_can_be_corrected_on_the_screen(own):
    from openpyxl import Workbook
    book = Workbook()
    names = [c.name for c in KINDS["expected_flows"]]
    row = own.flow("X-1", account="NOSTRO-USD-1", counterparty="Nowhere", amount=1234.5,
                   date=datetime(own.today.year, own.today.month, own.today.day))
    book.active.append(names)
    book.active.append([row.get(n) for n in names])
    data = io.BytesIO()
    book.save(data)
    assert own.raw("expected_flows", data.getvalue(), name="a.xlsx").json()["quarantined"] == 1
    waiting = own.waiting()[0]
    values = {v["column"]: v["value"] for v in waiting["values"]}
    assert (values["amount"], values["date"], values["time"]) == ("1234.5", str(own.today), "14:00")
    fixed = own.post(f"/uploads/quarantine/{waiting['id']}/fix",
                     {"values": values | {"counterparty": "kestrel bank"}}, "analyst").json()
    assert fixed["saved"] and float(own.demo.flow("X-1").amount) == 1234.5


# --- names ---


def test_39_an_alias_is_used_everywhere_and_a_similar_name_is_never_guessed(own):
    plain = own.flow("A-1", account="NOSTRO-USD-1", counterparty="KESTREL-BK.")
    assert own.load("expected_flows", plain)["quarantined"] == 1
    own.load("aliases", ALIASES[1])
    assert own.load("expected_flows", plain, name="b.csv")["quarantined"] == 1  # the alias is not approved yet
    own.approve()
    assert own.load("expected_flows", plain, name="c.csv")["new"] == 1
    kestrel = own.demo.rows(Counterparty, Counterparty.name == "Kestrel Bank")[0]
    assert own.demo.flow("A-1").counterparty_id == kestrel.id and not own.waiting()
    own.load("bank_movements", own.move("A-2", "other text", account="NOSTRO-USD-1", counterparty="kestrel  bk",
                                        time="12:25"))
    came = own.demo.rows(Movement, Movement.servicer_ref == "A-2")[0]
    assert (came.counterparty_id, came.status) == (kestrel.id, "suggested")  # same bank and amount, close in time
    alike = own.load("expected_flows", own.flow("A-3", account="NOSTRO-USD-1", counterparty="Kestrel"))
    assert alike["quarantined"] == 1 and clean_name("Kestrel") != clean_name("Kestrel Bank")
    assert clean_name("KESTREL-BK.") == clean_name("Kestrel  bk")


def test_103_a_movement_of_an_unknown_bank_goes_to_review_and_blocks_nothing(own):
    own.own_bank()
    own.load("expected_flows", own.flow("U-1"), own.flow("U-2"))
    before = own.position()["balance"]
    answer = own.load("bank_movements", own.move("L-1", "U-1", counterparty="Nobody Knows"), own.move("L-2", "U-2"))
    assert (answer["new"], answer["needs_answer"], answer["quarantined"]) == (2, 1, 0)
    held = own.demo.rows(Movement, Movement.reference == "U-1")[0]
    assert (held.status, held.date_state) == ("held", "HELD_UNKNOWN_BANK")
    assert (own.demo.flow("U-1").status, own.demo.flow("U-2").status) == ("open", "settled")
    assert own.position()["balance"] == before + 100_000 and own.position()["figures"]["under_review"] == 100_000
    listed = own.get("/entries", state="needs_answer")["entries"]
    assert [(e["reference"], e["why"]) for e in listed] == [("U-1", "CLEM does not know this bank")]
    # A senior approves the other name, and the usual checks go on where they stopped.
    own.load("aliases", {"alias": "nobody knows", "bank": "Lakeside Bank"})
    own.approve()
    assert own.demo.flow("U-1").status == "settled" and own.position()["balance"] == before + 200_000


def test_a_person_can_answer_an_entry_of_an_unknown_bank(own):
    own.own_bank()
    own.load("expected_flows", own.flow("V-1"))
    own.load("bank_movements", own.move("V-9", "V-1", counterparty="Nobody Knows"))
    number = own.demo.rows(Movement, Movement.reference == "V-1")[0].id
    shown = own.get(f"/entries/{number}")
    assert [a["id"] for a in shown["answers"]] == ["count", "ignore", "not_sure"]
    assert shown["answers"][0]["usable_after"] == 1_100_000
    own.post(f"/entries/{number}/answer", {"answer": "count", "reason": "the bank confirmed it",
                                           "version": shown["version"]}, "analyst")
    assert own.demo.flow("V-1").status == "settled" and own.position()["balance"] == 1_100_000


def test_new_names_are_hidden_before_the_ai_sees_them(own):
    own.own_bank()
    with session_scope() as session:
        reference = reference_cache.get(session)
    mask = full_mask(reference, [])
    hidden = mask.hide(f"LAKESIDE BK paid USD Lakeside ({NEW}) through Lakeside Bank, and KESTREL BK did not.")
    assert not any(word in hidden for word in ("LAKESIDE", "Lakeside", "KESTREL", NEW))
    assert "Lakeside Bank" in mask.show(hidden)


# --- the business day ---


US = {"time_zone": "America/New_York", "closes": "19:00", "open_days": [0, 1, 2, 3, 4]}


@pytest.mark.parametrize(("india", "expected"), [
    ("2026-01-09T08:00", "2026-01-09"), ("2026-01-10T05:00", "2026-01-10T05:00"),
    ("2026-01-10T05:31", "2026-01-12"),  # after 7 p.m. on Friday in New York it is already Monday's day
    ("2026-07-10T08:00", "2026-07-10"), ("2026-07-11T04:29", "2026-07-10"), ("2026-07-11T04:31", "2026-07-13"),
])
def test_40_a_us_account_has_its_own_business_day(india, expected):
    """08:00 Friday and 05:00 Saturday in India are both Friday, in winter. In July New York is one hour ahead."""
    expected = "2026-01-09" if expected == "2026-01-10T05:00" else expected
    moment = datetime.fromisoformat(india).replace(tzinfo=zone()).astimezone(UTC)
    assert business_date(Account(calendar=Calendar(**US)), moment) == date.fromisoformat(expected)


def test_40_the_hours_are_data_and_the_demo_day_does_not_change(own):
    with session_scope() as session:
        saved = session.scalar(select(Calendar).where(Calendar.code == "US"))
        assert {k: getattr(saved, k) for k in US} == US
        account, now = Account(calendar=saved), read_clock(session)["now"]
        us_day = business_date(account, now)
    before = own.balances()
    own.own_bank(calendar="US", opening_balance_date=us_day)
    assert own.position()["calendar"] == "US dollar payments (Fedwire hours)" and not own.position()["opening_is_old"]
    assert own.balances() == before | {NEW: 1_000_000.0}


# --- history ---


def _delays(own, count: int = 30, delay: int = 200, bank: str = "Kestrel Bank") -> list[dict]:
    rows = []
    for number in range(count):
        due = datetime.combine(own.today - timedelta(days=number + 1), datetime.min.time()) + timedelta(hours=13)
        rows.append({"bank": bank, "expected_time": f"{due:%Y-%m-%d %H:%M}", "amount": "1000",
                     "actual_time": f"{due + timedelta(minutes=delay):%Y-%m-%d %H:%M}"})
    return rows


def test_104_past_receipts_change_the_chance_of_that_bank_only(own):
    own.demo.go("13:30")
    case = next(c for c in own.demo.cases("late_receipt") if "Kestrel" in c.title)
    first = own.demo.card(case)
    assert first.inputs["arrival_facts"][0]["history"] == "made-up"
    others = {p: d for p, d in today_picture().reference.delays.items() if p != case_party(own, case)}
    answer = own.load("past_delays", *_delays(own))
    assert (answer["saved"], answer["new"]) == (True, 30)
    fact = own.demo.card(case).inputs["arrival_facts"][0]
    assert (fact["history"], fact["history_cases"], fact["arrived"]) == ("real", 30, 0)
    assert own.demo.card(case).result["chance"] > first.result["chance"]
    reference = today_picture().reference
    assert {p: d for p, d in reference.delays.items() if p != case_party(own, case)} == others
    assert reference.delays_from(case_party(own, case)) == "real"
    shown = own.get(f"/cases/{case.id}")
    assert (shown["past_delays_from"], shown["card"]["arrival_facts"][0]["history"]) == ("real", "real")
    explained = str(own.get(f"/cases/{case.id}")["card"]["explain"])
    assert "Real history, 30 cases" in explained
    assert own.load("past_delays", *_delays(own))["new"] == 0  # the same file again changes nothing


def case_party(own, case) -> int:
    return own.demo.rows(ExpectedFlow, ExpectedFlow.id == case.expected_id)[0].counterparty_id


def test_105_a_past_receipt_without_a_real_time_is_not_used(own):
    rows = _delays(own, 3)
    rows[1]["actual_time"] = rows[1]["actual_time"][:10]
    future = _delays(own, 1)[0] | {"actual_time": f"{own.today + timedelta(days=1)} 10:00", "amount": "7"}
    answer = own.load("past_delays", *rows, future)
    assert (answer["new"], answer["quarantined"]) == (2, 2)
    assert ["real time" in r["problems"][0]["fix"] or "future" in r["problems"][0]["fix"]
            for r in own.waiting(kind="past_delays")] == [True, True]
    assert len(own.demo.rows(ReceiptHistory, ReceiptHistory.source == "loaded")) == 2
    assert all(a["missing_rows"]["total"] == 0 for a in own.get("/position")["accounts"])  # it is not today's money


def test_past_unplanned_cash_makes_a_forecast_and_says_where_it_comes_from(own):
    own.own_bank()
    assert own.position()["forecast"] is None and own.position("OPS-USD-1")["forecast"]["history"] == "made-up"
    rows = [{"account": NEW, "date": own.today - timedelta(days=back),
             "half_hour": f"{8 + n // 2:02d}:{n % 2 * 30:02d}",
             "net_amount": "-2,000.00" if n > 9 else "1,000.00"} for back in range(1, 7) for n in range(20)]
    answer = own.load("past_unplanned", *rows, rows[0] | {"half_hour": "08:10"}, rows[0] | {"date": own.today})
    assert (answer["new"], answer["quarantined"]) == (120, 2)
    forecast = own.position()["forecast"]
    assert (forecast["history"], forecast["history_days"], len(forecast["slots"]) > 5) == ("real", 6, True)
    assert forecast["slots"][-1]["middle"] < 0 and forecast["only_out"]
    # A credit that nobody planned must be checked on this account, so CLEM never plans with one.
    assert all(s["high"] <= 0 for s in forecast["slots"])


def test_a_new_demo_day_keeps_your_accounts_and_history(own):
    own.own_bank(opening_balance_date=own.today - timedelta(days=1))
    own.load("past_delays", *_delays(own, 3, bank="LAKESIDE BK"))
    own.load("expected_flows", own.flow("Z-1", amount="x"))
    new_demo_day()
    account = own.position()
    assert (account["balance"], account["missing_rows"]["total"], account["opening_is_old"]) == (1_000_000, 0, True)
    assert len(own.demo.rows(ReceiptHistory, ReceiptHistory.source == "loaded")) == 3
    assert {f.name for f in own.demo.rows(SourceFile)} == {
        "banks.csv", "aliases.csv", "accounts.csv", "past_delays.csv"}


def test_the_origin_of_the_data_is_shown(own):
    assert own.position("NOSTRO-USD-1")["origin"] == "made-up" and own.get("/value")["origin"] == "made-up"
    own.own_bank()
    assert own.position()["origin"] == "real"
    own.load("bank_movements", own.move("O-1", "O-1", account="NOSTRO-USD-1", counterparty="Kestrel Bank"))
    assert own.position("NOSTRO-USD-1")["origin"] == "mixed"


# --- the migration ---


def test_108_the_migration_goes_forward_and_back_and_a_failure_changes_nothing(own):
    config = Config(str(Path(setup.__file__).resolve().parents[1] / "alembic.ini"))

    def state() -> tuple:
        with session_scope() as session:
            version = session.scalar(text("SELECT version_num FROM clem.alembic_version"))
            tables = set(session.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'clem'")))
            columns = {(t, c) for t, c in session.execute(text(
                "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'clem'"))}
            money = session.execute(text("SELECT code, opening_balance FROM clem.account ORDER BY code")).all()
            past = session.scalar(text("SELECT count(*) FROM clem.unscheduled_day"))
        return version, tables, columns, money, past

    def without_own_data() -> None:
        with changing() as session:
            forget_own_data(session)
    own.load("banks", BANK)
    now = state()
    with pytest.raises(RuntimeError, match="accounts, banks or names of your own"):
        command.downgrade(config, "0009")
    assert state() == now
    without_own_data()
    now = state()
    command.downgrade(config, "0009")
    try:
        old = state()
        assert old[0] == "0009" and old[3:] == now[3:]
        assert not {"calendar", "quarantine_row", "reference_change", "counterparty_alias"} & old[1]
        with session_scope() as session:  # a table with the same name makes the last step fail
            session.execute(text("CREATE TABLE clem.quarantine_row (id integer)"))
        before = state()
        with pytest.raises(DBAPIError, match="already exists"):
            command.upgrade(config, "head")
        assert state() == before
        with session_scope() as session:
            session.execute(text("DROP TABLE clem.quarantine_row"))
        assert state() == old
    finally:
        command.upgrade(config, "head")
    assert state() == now


# --- section 8: the outside-data script, with the files of the sample pack ---


def test_the_outside_data_script(own):
    sign_in(own.web, "dataowner")
    sent = own.web.get("/api/uploads/sample-pack")
    pack = zipfile.ZipFile(io.BytesIO(sent.content))
    files = {name[0]: pack.read(name) for name in pack.namelist()}
    demo_before = own.balances()

    def load(number: str, kind: str) -> dict:
        answer = own.raw(kind, files[number], name=f"{number}.csv").json()
        assert answer["saved"], answer
        return answer

    for number, kind in (("1", "banks"), ("2", "aliases"), ("3", "accounts")):
        load(number, kind)
    assert own.position() is None and own.approve("dataowner").status_code == 403
    assert own.approve().status_code == 200
    assert own.position()["balance"] == 1_000_000
    assert load("4", "past_delays")["new"] == 30 and load("5", "past_unplanned")["new"] == 200
    banks = {b["record"]["name"]: b for b in own.get("/settings/reference")["banks"]}
    assert (banks["Lakeside Bank"]["history"], banks["Lakeside Bank"]["cases"]) == ("real", 30)
    assert banks["Kestrel Bank"]["history"] == "made-up"
    answer = load("6", "expected_flows")
    assert (answer["new"], answer["quarantined"], own.position()["missing_rows"]["total"]) == (3, 2, 2)
    answer = load("7", "expected_flows")
    assert (answer["new"], answer["cleared"], own.position()["missing_rows"]["total"]) == (2, 2, 0)
    load("8", "bank_movements")
    assert own.demo.flow("KST-9002").status == "settled" and own.position()["balance"] == 1_300_000
    assert [e["reference"] for e in own.get("/entries", state="needs_answer")["entries"]] == ["WHO-77"]
    load("9", "accounts")
    assert own.approve().status_code == 200 and own.position("US-HOURS-USD-1")["balance"] == 750_000
    assert {k: v for k, v in own.balances().items() if k in demo_before} == demo_before

    own.demo.go("13:20")  # 2,000,000 was due at 13:00, and 1,500,000 must leave at 16:30
    case = next(c for c in own.demo.cases("late_receipt") if "Lakeside" in c.title)
    fact = own.demo.card(case).inputs["arrival_facts"][0]
    assert (fact["history"], fact["history_cases"]) == ("real", 30)
    assert own.demo.card(case).result["shortfall"] > 0
    option = next(o["id"] for o in own.demo.card(case).result["options"] if o["available"] and o["id"] != "wait")
    own.demo.propose("treasurer", case, option, "the bank confirmed nothing")
    own.demo.answer("checker", case)
    own.demo.go("14:05")  # the receipt that was corrected in the quarantine arrives, and it counts once
    own.load("bank_movements", own.move("LKB-3", "NEW-9004", amount="50,000.00", time="14:02"))
    own.demo.go("17:00")
    assert own.demo.flow("OUT-9003").status == "settled"
    assert len(own.demo.rows(Movement, Movement.reference == "NEW-9004")) == 1
    assert own.get("/checks")["checks"] and not any(c["records"] for c in own.get("/checks")["checks"])
