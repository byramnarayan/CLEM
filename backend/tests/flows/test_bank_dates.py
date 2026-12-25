"""Bank entries with an old, future or unclear date (spec 5.1, acceptance tests 11 to 20, 42 to 44 and 48 to 58).

What the fix must give to these tests:
- the answer of /api/bank-files gets a "held" list when something is held: [{"reference": ..., "reason": "HELD_..."}]
- the account in /api/position gets "held_debits": the total of the debits that may still lower the balance
- the saved event's payload gets "booking_date" (a date) and "date_notes" (a list of plain sentences)
"""

from contextlib import contextmanager

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.api.v1.cases.services import review
from app.api.v1.facts.services.held_entries import change_status
from app.api.v1.facts.services.readers.file_upload import load_file
from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.simulator.services.messages import camt054
from app.core.clock import at_local
from app.core.database import session_scope
from app.core.errors import ClemError
from app.models import Account, CaseEvent, Event, Match, Movement, MovementChange, Proposal, ReceiptHistory
from app.reference_cache import reference_cache
from app.setup import upgrade_tables
from app.worker.engine import change_now, move_clock
from tests.flows.clean_day import ACCOUNT, dates, start_clean_day
from tests.flows.test_api import client, sign_in  # noqa: F401

CAMT = {"camt.052": "Rpt", "camt.053": "Stmt", "camt.054": "Ntfctn"}
OPENING, ALL_IN = 12_000_000, 17_000_000


class Bank:
    """Sends bank files for USD Custody and reads what CLEM made of them."""

    def __init__(self, demo, web) -> None:
        self.demo, self.web = demo, web
        self.yesterday, self.today, self.tomorrow = dates(demo)
        self.delays_before = len(self.delays())

    def send(self, text: str, kind: str = "camt.054") -> dict:
        answer = self.web.post("/api/bank-files", json={"format": kind, "source": "Northgate Custody", "text": text})
        assert answer.status_code == 200, answer.text
        return answer.json()

    def camt(self, day, message="M1", kind="camt.054", value=None, reference="EXT-1001") -> str:
        """An entry booked at 12:50 on this day."""
        xml = camt054(message, ACCOUNT, "USD", "in", "5000000", reference, "Marlow Savings", at_local(day, "12:50"))
        if value:
            xml = xml.replace("</BookgDt>", f"</BookgDt><ValDt><Dt>{value}</Dt></ValDt>")
        return xml.replace("Ntfctn>", f"{CAMT[kind]}>")

    def balance(self) -> float:
        accounts = self.web.get("/api/position").json()["accounts"]
        return next(a["balance"] for a in accounts if a["code"] == ACCOUNT)

    def receipt(self) -> str:
        return self.demo.flow("EXT-1001").status

    def delays(self) -> list:
        return self.demo.rows(ReceiptHistory, ReceiptHistory.source == "observed")

    def new_delays(self) -> int:
        return len(self.delays()) - self.delays_before

    def last_event(self) -> Event:
        return self.demo.rows(Event, Event.source == "Northgate Custody")[-1]


@pytest.fixture
def bank(demo, client):  # noqa: F811
    start_clean_day(demo)
    demo.go("13:00")
    sign_in(client, "dataowner")
    found = Bank(demo, client)
    assert (found.balance(), found.receipt()) == (OPENING, "open")
    return found


def mt(booked, value=None, statement="MT1") -> str:
    """One credit for EXT-1001. MT940 and MT950 have the same lines here."""
    value = value or booked
    return (f":20:{statement}\n:25:{ACCOUNT}\n:28C:1/1\n:60F:C{booked:%y%m%d}USD12000000,00\n"
            f":61:{value:%y%m%d}{booked:%m%d}C5000000,00NTRFEXT-1001\n:62F:C{booked:%y%m%d}USD17000000,00\n")


def reasons(answer: dict) -> list[str]:
    return [h["reason"] for h in answer.get("held", [])]


def counted(answer: dict) -> int:
    return answer["new"] - len(answer.get("held", []))


@pytest.mark.parametrize("kind", ["camt.054", "camt.052", "camt.053", "mt940", "mt950"])
def test_11_and_12_a_credit_dated_yesterday_is_held(bank, kind):
    text = bank.camt(bank.yesterday, kind=kind) if kind in CAMT else mt(bank.yesterday)
    answer = bank.send(text, kind)
    assert (bank.receipt(), bank.balance()) == ("open", OPENING)
    assert (counted(answer), reasons(answer)) == (0, ["HELD_PRIOR_DAY"])


@pytest.mark.parametrize("kind", ["camt.054", "camt.052", "camt.053", "mt940", "mt950"])
def test_13_the_same_credit_dated_today_counts(bank, kind):
    answer = bank.send(bank.camt(bank.today, kind=kind) if kind in CAMT else mt(bank.today), kind)
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    assert (counted(answer), reasons(answer)) == (1, [])


def test_14_one_current_and_one_old_entry(bank):
    current, old = bank.camt(bank.today), bank.camt(bank.yesterday, reference="OLD-1")
    second = old[old.index("<Ntry>"):old.index("</Ntry>") + len("</Ntry>")]
    answer = bank.send(current.replace("</Ntry>", "</Ntry>" + second))
    assert (counted(answer), reasons(answer)) == (1, ["HELD_PRIOR_DAY"])
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    assert bank.demo.cases("unusual_cash") == []


def test_15_a_value_date_tomorrow_is_held(bank):
    answer = bank.send(bank.camt(bank.today, value=bank.tomorrow))
    assert (bank.receipt(), bank.balance()) == ("open", OPENING)
    assert (counted(answer), reasons(answer)) == (0, ["HELD_VALUE_DATE"])


def test_16_a_value_date_yesterday_counts(bank):
    answer = bank.send(bank.camt(bank.today, value=bank.yesterday))
    assert (bank.receipt(), bank.balance(), counted(answer)) == ("settled", ALL_IN, 1)


def test_17_the_converted_local_date_is_used(bank):
    """00:30 today in Tokyo is 21:00 yesterday in India. 20:00 yesterday in UTC is 01:30 today in India."""
    sent = f"{at_local(bank.today, '12:50').isoformat()}"
    not_yet = bank.send(bank.camt(bank.today).replace(sent, f"{bank.today}T00:30:00+09:00"))
    assert (bank.receipt(), bank.balance()) == ("open", OPENING)
    assert reasons(not_yet) == ["HELD_PRIOR_DAY"]
    bank.send(bank.camt(bank.today, message="M2").replace(sent, f"{bank.yesterday}T20:00:00+00:00"))
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)


def test_18_an_mt_entry_date_can_be_in_the_next_year():
    text = (f":20:Y\n:25:{ACCOUNT}\n:28C:1/1\n:60F:C261231USD0,00\n"
            ":61:2612310101C5000000,00NTRFEXT-1001\n:62F:C270101USD5000000,00\n")
    payload = read_message("mt940", text, "B")[0].payload
    assert payload.get("booking_date") == "2027-01-01"


def test_19_a_held_entry_sent_again_with_the_right_date_counts_once(bank):
    bank.send(bank.camt(bank.yesterday))
    assert (bank.receipt(), bank.balance()) == ("open", OPENING)
    again = bank.send(bank.camt(bank.today))
    assert (bank.receipt(), bank.balance(), counted(again)) == ("settled", ALL_IN, 1)
    bank.send(bank.camt(bank.today))
    assert bank.balance() == ALL_IN and bank.demo.cases("duplicate") == []
    versions = bank.demo.rows(Event, Event.type == "cash_movement", Event.payload["reference"].astext == "EXT-1001")
    assert len(versions) == 2 and versions[1].corrects_id == versions[0].id  # both versions are kept


def test_20_a_counted_entry_sent_again_changes_nothing(bank):
    bank.send(bank.camt(bank.today))
    movements = len(bank.demo.rows(Movement))
    again = bank.send(bank.camt(bank.today))
    assert (again["new"], again["already_known"]) == (0, 1)
    assert (bank.balance(), len(bank.demo.rows(Movement)), bank.new_delays()) == (ALL_IN, movements, 1)


def test_42_a_held_entry_saves_no_delay(bank):
    bank.send(bank.camt(bank.yesterday))
    assert bank.new_delays() == 0


@pytest.mark.parametrize("kind", ["camt.054", "mt940"])
def test_43_a_date_without_a_time_counts_but_saves_no_delay(bank, kind):
    moment = at_local(bank.today, "12:50").isoformat()
    text = mt(bank.today) if kind == "mt940" else bank.camt(bank.today).replace(
        f"<BookgDt><DtTm>{moment}</DtTm></BookgDt>", f"<BookgDt><Dt>{bank.today}</Dt></BookgDt>")
    bank.send(text, kind)
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    assert bank.new_delays() == 0


def test_44_a_missing_value_date_is_marked(bank):
    bank.send(bank.camt(bank.today))
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    assert "value date not given" in bank.last_event().payload.get("date_notes", [])


# --- rules of Phase 1 that have no number in the spec ---


def test_a_time_without_an_offset_is_read_as_utc_and_marked(bank):
    moment = at_local(bank.today, "12:50")
    bank.send(bank.camt(bank.today).replace(moment.isoformat(), f"{moment:%Y-%m-%dT%H:%M:%S}"))
    assert bank.balance() == ALL_IN
    assert "UTC was assumed" in bank.last_event().payload.get("date_notes", [])


def test_a_date_that_cannot_be_known_is_held(bank):
    """No entry date, and no closing balance that gives the statement date."""
    text = mt(bank.today).replace(f"{bank.today:%m%d}C5000000", "C5000000").split(":62F:")[0]
    answer = bank.send(text, "mt940")
    assert (bank.receipt(), bank.balance()) == ("open", OPENING)
    assert reasons(answer) == ["HELD_UNCLEAR"]


def test_a_booking_date_from_the_closing_balance_is_marked(bank):
    bank.send(mt(bank.today).replace(f"{bank.today:%m%d}C5000000", "C5000000"), "mt940")
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    assert "booking date taken from the closing balance date" in bank.last_event().payload.get("date_notes", [])


def test_a_held_debit_does_not_change_the_balance(bank):
    answer = bank.send(bank.camt(bank.tomorrow).replace("CRDT", "DBIT"))
    assert (bank.balance(), reasons(answer)) == (OPENING, ["HELD_FUTURE"])


def test_48_a_replaced_version_is_never_counted(bank):
    first = bank.send(bank.camt(bank.tomorrow))
    assert (bank.balance(), reasons(first)) == (OPENING, ["HELD_FUTURE"])
    assert counted(bank.send(bank.camt(bank.today))) == 1
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    move_clock(at_local(bank.tomorrow, "13:30"))
    first = bank.demo.rows(Movement, Movement.reference == "EXT-1001")[0]
    assert first.status == "replaced"
    assert bank.demo.cases("duplicate") == bank.demo.cases("unusual_cash") == []


def test_49_money_with_a_later_value_date_goes_to_review(bank):
    bank.send(bank.camt(bank.today, value=bank.tomorrow))
    assert (bank.balance(), bank.demo.cases("unusual_cash")) == (OPENING, [])
    move_clock(at_local(bank.tomorrow, "00:15"))
    before = bank.balance()
    move_clock(at_local(bank.tomorrow, "13:30"))
    assert bank.balance() == before  # nothing was added by itself
    case = bank.demo.case("unusual_cash")
    first = bank.demo.rows(CaseEvent, CaseEvent.case_id == case.id)[0]
    assert "may already be in the opening balance" in first.text


def test_50_a_later_booking_time_counts_once_at_that_time(bank):
    early = bank.camt(bank.today).replace(at_local(bank.today, "12:50").isoformat(),
                                          at_local(bank.today, "13:10").isoformat())
    answer = bank.send(early)
    assert (bank.receipt(), bank.balance(), reasons(answer)) == ("open", OPENING, ["HELD_FUTURE"])
    bank.demo.go("13:09")
    assert bank.balance() == OPENING
    bank.demo.go("13:10")
    assert (bank.receipt(), bank.balance()) == ("settled", ALL_IN)
    bank.demo.go("13:30")
    movement = bank.demo.rows(Movement, Movement.reference == "EXT-1001")[0]
    assert len(bank.demo.rows(Match, Match.movement_id == movement.id)) == 1 and bank.balance() == ALL_IN


def test_51_old_entries_do_not_refresh_the_last_heard_time(bank):
    def heard():
        feeds = bank.web.get("/api/feeds").json()["feeds"]
        return [(f["code"], f["state"], f["last_signal"]) for f in feeds]
    bank.demo.play("break_feed").go("13:45")
    before = heard()
    bank.send(bank.camt(bank.yesterday))
    assert heard() == before


def test_52_an_unclear_debit_warns_and_blocks_accepting_the_risk(bank):
    """At 13:30 the $14M payment is $2M short, so a card with options is open."""
    file = mt(bank.today, statement="MT2").replace(f"{bank.today:%m%d}C5000000", "D3000000").split(":62F:")[0]
    answer = bank.send(file.replace("EXT-1001", "FEE-1"), "mt940")
    assert (bank.balance(), reasons(answer)) == (OPENING, ["HELD_UNCLEAR"])
    bank.demo.go("13:30")
    accounts = bank.web.get("/api/position").json()["accounts"]
    assert next(a.get("held_debits") for a in accounts if a["code"] == ACCOUNT) == 3_000_000
    case = next(c for c in bank.demo.cases("late_receipt") if c.account_id and "Marlow" in c.title)
    wait = next(o for o in bank.demo.card(case).result["options"] if o["id"] == "wait")
    assert not wait["available"] and "must be checked first" in wait["why_not"]


def test_53_an_old_row_is_held_and_the_good_rows_load(bank):
    """Phase 6 changed this. Before, one old row stopped the whole file. The old row still never counts."""
    names = "bank_reference,reference,account,counterparty,direction,amount,currency,date,time"
    row = "{},{},CUSTODY-USD-1,Marlow Savings,in,5000000.00,USD,{},12:50"
    data = "\n".join([names, row.format("A-1", "EXT-1001", bank.today), row.format("A-2", "OLD-1", bank.yesterday)])
    movements = len(bank.demo.rows(Movement))
    answer = load_file("bank_movements", "a.csv", data.encode(), "1,234.56")
    assert (answer["saved"], answer["new"], answer["needs_answer"], answer["problems"]) == (True, 2, 1, [])
    assert (bank.receipt(), bank.balance(), len(bank.demo.rows(Movement))) == (
        "settled", OPENING + 5_000_000, movements + 2)
    old = bank.demo.rows(Movement, Movement.reference == "OLD-1")[0]
    assert (old.status, old.date_state, old.counted_on) == ("held", "HELD_PRIOR_DAY", None)


# --- the fix itself ---


@contextmanager
def next_day_question(bank, opening, direction="CRDT"):
    """A $5M entry was booked today for use from tomorrow. Tomorrow starts with this opening balance."""
    bank.send(bank.camt(bank.today, value=bank.tomorrow).replace("CRDT", direction))
    with session_scope() as session:
        account = session.scalar(select(Account).where(Account.code == ACCOUNT))
        before, account.opening_balance = account.opening_balance, opening
    reference_cache.clear()
    try:
        move_clock(at_local(bank.tomorrow, "00:15"))
        sign_in(bank.web, "analyst")
        yield bank.demo.case("unusual_cash")
    finally:
        with session_scope() as session:
            session.scalar(select(Account).where(Account.code == ACCOUNT)).opening_balance = before
        reference_cache.clear()


def answer_question(bank, case, words):
    return bank.web.post(f"/api/cases/{case.id}/opening-balance", json={"answer": words})


def changes(bank, case) -> list[tuple]:
    return [(c.old_status, c.new_status, c.by) for c in
            bank.demo.rows(MovementChange, MovementChange.movement_id == case.movement_id)]


def test_54_yes_the_money_is_already_in_the_opening_balance(bank):
    with next_day_question(bank, ALL_IN) as case:
        question = bank.web.get(f"/api/cases/{case.id}").json()["opening_question"]
        assert (question["opening_balance"], question["entry"]["amount"]) == (ALL_IN, 5_000_000)
        assert answer_question(bank, case, "yes").status_code == 200
        assert bank.balance() == ALL_IN
        assert bank.demo.case("unusual_cash").step == "closed"
        assert changes(bank, case) == [("held", "not_counted", "Asha Menon")]
        assert bank.web.get("/api/feeds").json()["held"] == []


def test_55_no_adds_the_money_once(bank):
    with next_day_question(bank, OPENING) as case:
        assert answer_question(bank, case, "no").status_code == 200
        assert bank.balance() == ALL_IN
        assert answer_question(bank, case, "no").status_code == 409
        assert bank.balance() == ALL_IN
        assert changes(bank, case) == [("held", "accepted", "Asha Menon")]
        assert bank.demo.case("unusual_cash").step == "closed"
        move_clock(at_local(bank.tomorrow, "13:30"))
        assert bank.balance() == ALL_IN


def test_56_not_sure_keeps_the_entry_held(bank):
    with next_day_question(bank, OPENING) as case:
        assert answer_question(bank, case, "not_sure").status_code == 200
        assert bank.balance() == OPENING
        assert [h["reference"] for h in bank.web.get("/api/feeds").json()["held"]] == ["EXT-1001"]
        assert bank.demo.case("unusual_cash").step != "closed"
        assert changes(bank, case) == [("held", "held", "Asha Menon")]
        assert answer_question(bank, case, "no").status_code == 200  # the person can still answer later
        assert bank.balance() == ALL_IN


@pytest.mark.parametrize("how", ["real_money", "known", "finish"])
def test_only_the_question_can_end_the_review_of_held_money(bank, how):
    with next_day_question(bank, OPENING) as case:
        with pytest.raises(ClemError, match="already in the opening balance"):
            if how == "finish":
                change_now(lambda p: review.finish(p, bank.demo.users["senior"], case.id, "Checked by phone"))
            else:
                bank.demo.dismiss("senior", case, how)
        assert bank.balance() == OPENING and changes(bank, case) == []
        can = bank.web.get(f"/api/cases/{case.id}").json()["can"]
        assert (can["dismiss"], can["finish"]) == (False, False)


def test_the_question_works_for_a_held_debit(bank):
    with next_day_question(bank, OPENING, "DBIT") as case:
        assert answer_question(bank, case, "no").status_code == 200
        assert bank.balance() == OPENING - 5_000_000


def account_and_card(bank) -> tuple[dict, dict]:
    account = next(a for a in bank.web.get("/api/position").json()["accounts"] if a["code"] == ACCOUNT)
    return account, bank.demo.card(next(c for c in bank.demo.cases("late_receipt") if "Marlow" in c.title)).result


@pytest.mark.parametrize("due", ["later today", "tomorrow"])
def test_57_only_a_debit_due_today_is_in_the_warning(bank, due):
    bank.demo.go("13:30")
    at = at_local(bank.today, "12:50").isoformat()
    later = (at_local(bank.today, "18:30") if due == "later today" else at_local(bank.tomorrow, "10:00")).isoformat()
    bank.send(bank.camt(bank.today, reference="FEE-1").replace("CRDT", "DBIT").replace(at, later))
    account, card = account_and_card(bank)
    today = due == "later today"
    assert (account["balance"], account["held_debits"], account["later_debits"]) == (
        (OPENING, 5_000_000, 0) if today else (OPENING, 0, 5_000_000))
    assert any("Cash may be too high by $5M" in note for note in card["notes"]) == today
    assert any("dated tomorrow or later" in note for note in card["notes"]) != today
    assert next(o for o in card["options"] if o["id"] == "wait")["available"]


@pytest.mark.parametrize("status", ["held", "replaced", "not_counted"])
def test_58_the_undo_stops_while_an_entry_does_not_count(bank, status):
    bank.send(bank.camt(bank.tomorrow))
    with session_scope() as session:
        movement = session.scalar(select(Movement).where(Movement.reference == "EXT-1001"))
        change_status(session, movement, status, "test", bank.demo.at("13:00"), "for this test")
        version = session.scalar(text("SELECT version_num FROM clem.alembic_version"))
    try:
        with pytest.raises(RuntimeError, match="1 entries do not count today"):
            command.downgrade(Config("alembic.ini"), "0004")
        with session_scope() as session:
            assert session.scalar(text("SELECT version_num FROM clem.alembic_version")) == version
            assert session.scalar(select(Movement).where(Movement.reference == "EXT-1001")).status == status
    finally:
        upgrade_tables()


def test_an_old_debit_gets_only_a_note(bank):
    bank.send(bank.camt(bank.yesterday, reference="FEE-1").replace("CRDT", "DBIT"))
    bank.demo.go("13:30")
    account = next(a for a in bank.web.get("/api/position").json()["accounts"] if a["code"] == ACCOUNT)
    assert (account["balance"], account["held_debits"], account["earlier_debits"]) == (OPENING, 0, 5_000_000)
    card = bank.demo.card(next(c for c in bank.demo.cases("late_receipt") if "Marlow" in c.title)).result
    assert next(o for o in card["options"] if o["id"] == "wait")["available"]
    assert any("from an earlier day are held" in note for note in card["notes"])


def test_an_unclear_debit_ends_an_accepted_risk(bank):
    bank.demo.go("13:30")
    case = next(c for c in bank.demo.cases("late_receipt") if "Marlow" in c.title)
    bank.demo.propose("treasurer", case, "wait", reason="We know the sender")
    file = mt(bank.today, statement="MT2").replace(f"{bank.today:%m%d}C5000000", "D3000000").split(":62F:")[0]
    bank.send(file.replace("EXT-1001", "FEE-1"), "mt940")
    assert bank.demo.rows(Proposal, Proposal.case_id == case.id)[-1].status == "stale"
    with pytest.raises(ClemError, match="checked first"):
        bank.demo.propose("treasurer", case, "wait", reason="We know the sender")


def test_the_case_owner_is_told_why_an_approved_risk_is_out_of_date(bank):
    bank.demo.go("13:30")
    case = next(c for c in bank.demo.cases("late_receipt") if "Marlow" in c.title)
    bank.demo.propose("treasurer", case, "wait", reason="We know the sender")
    bank.demo.answer("checker", case)
    file = mt(bank.today, statement="MT2").replace(f"{bank.today:%m%d}C5000000", "D3000000").split(":62F:")[0]
    bank.send(file.replace("EXT-1001", "FEE-1"), "mt940")
    shown = bank.web.get(f"/api/cases/{case.id}").json()
    assert shown["proposals"][-1]["status"] == "stale"
    assert shown["out_of_date"].startswith(shown["owner"]["name"])
    assert "A held debit of $3M must be checked first" in shown["out_of_date"]


def test_every_file_type_uses_the_one_check(bank, monkeypatch):
    from app.api.v1.facts.services.readers import event_store
    from app.api.v1.facts.services.readers.upload import check
    from app.api.v1.facts.services.readers.upload.samples import sample
    calls, real = [], event_store.check_entry
    for place in (event_store, check):
        monkeypatch.setattr(place, "check_entry", lambda *a: calls.append(1) or real(*a))
    now = bank.demo.at("13:00")
    for number, kind in enumerate(CAMT):
        bank.send(bank.camt(bank.today, message=f"T{number}", kind=kind, reference=f"R-{number}"), kind)
    for kind in ("mt940", "mt950"):
        bank.send(mt(bank.today, statement=kind).replace("EXT-1001", kind), kind)
    assert len(calls) == 5
    for ending in ("csv", "xlsx"):
        calls.clear()
        file = sample("bank_movements", ending, now)
        assert not load_file("bank_movements", f"a.{ending}", file, "1,234.56")["problems"] and calls


def test_every_status_change_is_kept_and_cannot_be_edited(bank):
    bank.send(bank.camt(bank.today))
    movement = bank.demo.rows(Movement, Movement.reference == "EXT-1001")[0]
    change = bank.demo.rows(MovementChange, MovementChange.movement_id == movement.id)[0]
    assert (change.old_status, change.new_status, change.reason) == ("new", "matched", "exact reference")
    for words in ("UPDATE clem.movement_change SET id = id", "DELETE FROM clem.movement_change"):
        with pytest.raises(DBAPIError, match="only be added"), session_scope() as session:
            session.execute(text(words))
