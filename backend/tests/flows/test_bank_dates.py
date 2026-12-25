"""Bank entries with an old, future or unclear date (spec 5.1, acceptance tests 11 to 20 and 42 to 44).

What the fix must give to these tests:
- the answer of /api/bank-files gets a "held" list when something is held: [{"reference": ..., "reason": "HELD_..."}]
- the saved event's payload gets "booking_date" (a date) and "date_notes" (a list of plain sentences)
"""

import pytest

from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.simulator.services.messages import camt054
from app.core.clock import at_local
from app.models import Event, Movement, ReceiptHistory
from app.worker.engine import move_clock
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
    versions = bank.demo.rows(Event, Event.source == "Northgate Custody")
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


def test_a_held_debit_does_not_change_the_balance(bank):
    answer = bank.send(bank.camt(bank.tomorrow).replace("CRDT", "DBIT"))
    assert (bank.balance(), reasons(answer)) == (OPENING, ["HELD_FUTURE"])


def test_a_held_entry_is_checked_again_on_the_next_day(bank):
    """The plan of yesterday is closed by then, so the money goes to a person and is never lost."""
    bank.send(bank.camt(bank.today, value=bank.tomorrow))
    assert bank.demo.cases("unusual_cash") == []
    move_clock(at_local(bank.tomorrow, "08:15"))
    titles = [c.title for c in bank.demo.cases("unusual_cash") if c.movement_id]
    assert titles == ["$5M arrived that nobody expected"]


def test_an_old_file_does_not_wake_a_silent_feed(bank):
    bank.demo.play("break_feed").go("13:45")
    before = [(f["code"], f["state"], f["last_signal"]) for f in bank.web.get("/api/feeds").json()["feeds"]]
    bank.send(bank.camt(bank.yesterday))
    assert [(f["code"], f["state"], f["last_signal"]) for f in bank.web.get("/api/feeds").json()["feeds"]] == before
