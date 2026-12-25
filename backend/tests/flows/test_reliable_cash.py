"""Phase 3, reliable cash: tests 21 to 25, 72, 73 and 75 to 82 (docs/specs/phase-3-reliable-cash.md).

Bank files for USD Custody, on the clean day of the acceptance tests. Its opening balance is $11M, and $1M came this
morning, so CLEM starts at $12M.
"""
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.clock import at_local
from app.core.database import session_scope
from app.models import Case, Event, Movement, MovementChange, Proposal, ProposalResult, ReceiptHistory, Statement
from app.worker.engine import move_clock
from tests.flows.clean_day import ACCOUNT
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.flows.test_bank_dates import ALL_IN, OPENING, bank, reasons  # noqa: F401

M = 1_000_000
CAMT = {"camt.052": "Rpt", "camt.053": "Stmt", "camt.054": "Ntfctn"}


def entry(day, ref="SVC-1", amount=5 * M, side="CRDT", status="BOOK", reversal=False, reference="EXT-1001", uetr=None,
          at="12:50", value=None, info="") -> str:
    def tag(name, value):
        return f"<{name}>{value}</{name}>" if value else ""
    booked = f"<BookgDt><DtTm>{at_local(day, at).isoformat()}</DtTm></BookgDt>" if day else ""
    return (f'<Ntry><Amt Ccy="USD">{amount}</Amt><CdtDbtInd>{side}</CdtDbtInd>{tag("RvslInd", reversal and "true")}'
            f"{tag('Sts', status and tag('Cd', status))}{booked}{tag('ValDt', value and tag('Dt', value))}"
            f"{tag('AcctSvcrRef', ref)}<NtryDtls><TxDtls><Refs>{tag('EndToEndId', reference)}{tag('UETR', uetr)}</Refs>"
            f"<RltdPties><Dbtr><Pty><Nm>Marlow Savings</Nm></Pty></Dbtr></RltdPties></TxDtls></NtryDtls>"
            f"{tag('AddtlNtryInf', info)}</Ntry>")


def balance(code, amount, day) -> str:
    return (f'<Bal><Tp><CdOrPrtry><Cd>{code}</Cd></CdOrPrtry></Tp><Amt Ccy="USD">{amount}</Amt>'
            f"<CdtDbtInd>CRDT</CdtDbtInd><Dt><Dt>{day}</Dt></Dt></Bal>")


def camt(message, *parts, kind="camt.054", account=ACCOUNT) -> str:
    return (f"<Document><{CAMT[kind]}><Id>{message}</Id><Acct><Id><Othr><Id>{account}</Id></Othr></Id></Acct>"
            f"{''.join(parts)}</{CAMT[kind]}></Document>")


def details(bank, body, kind="camt.054", source="Northgate Custody") -> dict:  # noqa: F811
    answer = bank.web.post("/api/bank-files?details=true", json={"format": kind, "source": source, "text": body})
    assert answer.status_code == 200, answer.text
    return answer.json()


def account(bank) -> dict:  # noqa: F811
    found = next(a for a in bank.web.get("/api/position").json()["accounts"] if a["code"] == ACCOUNT)
    f = found["figures"]
    assert f["bank_balance"] == f["usable"] + f["under_review"] - f["held_debits"], f  # stage 6, always
    assert f["usable"] == found["balance"]
    return found


def late_case(bank) -> Case:  # noqa: F811
    return next(c for c in bank.demo.cases("late_receipt") if "Marlow" in c.title)


def wait_option(bank) -> dict:  # noqa: F811
    return next(o for o in bank.demo.card(late_case(bank)).result["options"] if o["id"] == "wait")


def movement(bank, ref="SVC-1", reversal=False) -> Movement:  # noqa: F811
    return bank.demo.rows(Movement, Movement.servicer_ref == ref, Movement.is_reversal == reversal)[-1]


def answer(bank, row, words, who="senior", reason="Checked with the bank", version=None, **more):  # noqa: F811
    sign_in(bank.web, who)
    shown = bank.web.get(f"/api/entries/{row.id}").json()
    return bank.web.post(f"/api/entries/{row.id}/answer", json={
        "answer": words, "reason": reason, "version": shown["version"] if version is None else version, **more})


# --- pending and booked ---

@pytest.mark.parametrize("ref", ["SVC-1", None])
def test_21_pending_then_booked_counts_once(bank, ref):  # noqa: F811
    first = bank.send(camt("R1", entry(bank.today, ref, status="PDNG"), kind="camt.052"), "camt.052")
    assert (reasons(first), bank.balance(), bank.receipt()) == (["HELD_PENDING"], OPENING, "open")
    bank.send(camt("S1", entry(bank.today, ref), kind="camt.053"), "camt.053")
    assert (bank.balance(), bank.receipt()) == (ALL_IN, "settled")
    assert bank.demo.cases("duplicate") == bank.demo.cases("unusual_cash") == []
    assert [m.status for m in bank.demo.rows(Movement, Movement.reference == "EXT-1001")] == ["replaced", "matched"]
    bank.send(camt("R2", entry(bank.today, ref, status="PDNG"), kind="camt.052"), "camt.052")  # an old report again
    assert account(bank)["balance"] == ALL_IN


@pytest.mark.parametrize(("status", "state"), [("INFO", "HELD_INFO"), ("XXXX", "HELD_UNCLEAR")])
def test_other_statuses_never_count(bank, status, state):  # noqa: F811
    assert reasons(bank.send(camt("M1", entry(bank.today, status=status)))) == [state]
    assert account(bank)["balance"] == OPENING


def test_a_missing_status_counts_with_a_note_and_the_short_form_is_read(bank):  # noqa: F811
    bank.send(camt("M1", entry(bank.today, status=None)))
    assert bank.balance() == ALL_IN and "status not given" in movement(bank).date_notes
    short = entry(bank.today, "SVC-2", reference="X-2").replace("<Sts><Cd>BOOK</Cd></Sts>", "<Sts>PDNG</Sts>")
    assert reasons(bank.send(camt("M2", short))) == ["HELD_PENDING"]


# --- one entry in several messages ---

def test_23_the_same_entry_in_camt_054_and_camt_053(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today)))
    found = details(bank, camt("S1", entry(bank.today), kind="camt.053"), "camt.053", "Another name")
    assert (found["new"], found["already_known"]) == (0, 1)
    assert (bank.balance(), bank.demo.cases("duplicate")) == (ALL_IN, [])
    copy = bank.demo.rows(Event, Event.message_id == "S1/1")[0]
    assert copy.copy_of_id == movement(bank).event_id and len(bank.demo.rows(Movement, Movement.amount == 5 * M)) == 1


@pytest.mark.parametrize("first, second", [("SVC-1", None), (None, "SVC-1")])
def test_24_a_copy_without_a_servicer_reference_is_held(bank, first, second):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, first)))
    found = bank.send(camt("S1", entry(bank.today, second), kind="camt.053"), "camt.053")
    assert (reasons(found), bank.balance()) == (["HELD_POSSIBLE_COPY"], ALL_IN)
    assert bank.demo.cases("duplicate") == []
    held = bank.demo.rows(Movement, Movement.status == "held")[-1]
    assert answer(bank, held, "count").status_code == 200  # two real entries: now it is a duplicate for a person
    assert (account(bank)["balance"], len(bank.demo.cases("duplicate"))) == (ALL_IN, 1)


def test_two_references_are_two_entries_and_two_lines_are_never_copies(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today), entry(bank.today, "SVC-2")))
    assert (bank.balance(), len(bank.demo.cases("duplicate"))) == (ALL_IN, 1)
    found = bank.send(camt("N2", entry(bank.today, None, reference="A"), entry(bank.today, None, reference="A")))
    assert reasons(found) == []


def test_72_the_same_file_under_another_name_adds_nothing(bank):  # noqa: F811
    body = camt("N1", entry(bank.today, None))
    bank.send(body)
    events = len(bank.demo.rows(Event))
    found = details(bank, body, source="Somebody else")
    assert (found["new"], found["already_known"], found["file_known"]) == (0, 1, True)
    assert (bank.balance(), len(bank.demo.rows(Event))) == (ALL_IN, events)


def test_78_a_counted_entry_with_another_amount_is_a_conflict(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today)))
    changed = camt("S1", entry(bank.today, amount=4 * M), kind="camt.053")
    assert reasons(bank.send(changed, "camt.053")) == ["HELD_CONFLICT"]
    assert (account(bank)["balance"], bank.receipt()) == (ALL_IN, "settled")
    again = camt("S2", entry(bank.today, amount=4 * M), kind="camt.053")
    assert reasons(bank.send(again, "camt.053")) == []  # the same conflict is asked once


@pytest.mark.parametrize("words, cash, receipt", [("ignore", 17 * M, "settled"), ("count", 16 * M, "open")])
def test_a_person_solves_a_conflict(bank, words, cash, receipt):  # noqa: F811
    bank.send(camt("N1", entry(bank.today)))
    bank.send(camt("S1", entry(bank.today, amount=4 * M), kind="camt.053"), "camt.053")
    held = bank.demo.rows(Movement, Movement.status == "held")[0]
    assert answer(bank, held, words).status_code == 200
    assert (account(bank)["balance"], bank.receipt()) == (cash, receipt)
    assert answer(bank, held, words).status_code == 409
    assert account(bank)["balance"] == cash


def test_the_database_keeps_one_live_entry_for_each_key(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today)))
    with pytest.raises(IntegrityError), session_scope() as session:
        session.execute(text("""INSERT INTO clem.movement (id, event_id, account_id, direction, amount, reference,
            received_at, date_notes, status, is_reversal, entry_key) SELECT id + 1000, event_id, account_id, direction,
            amount, reference, received_at, date_notes, status, is_reversal, entry_key FROM clem.movement
            WHERE servicer_ref = 'SVC-1'"""))


# --- reversals ---

def undo(day, ref="SVC-1", **more) -> str:
    return entry(day, ref, **{"side": "DBIT", "reversal": True, "at": "12:55", **more})


def test_22_a_reversed_credit_opens_the_receipt_and_its_case(bank):  # noqa: F811
    bank.demo.go("13:30")
    bank.send(camt("N1", entry(bank.today)))
    bank.demo.accept("senior", late_case(bank))
    assert (bank.receipt(), late_case(bank).step, bank.new_delays()) == ("settled", "closed", 1)
    found = details(bank, camt("N2", undo(bank.today, "REV-9")))  # linked by its reference and amount
    assert found["reversed"] == 1
    assert (account(bank)["balance"], bank.receipt(), late_case(bank).step) == (OPENING, "open", "resolving")
    assert bank.demo.cases("unusual_cash") == [] and bank.new_delays() == 0
    assert bank.demo.card(late_case(bank)).result["shortfall"] == 2 * M
    assert movement(bank, "REV-9", True).reverses_id == movement(bank).id
    last = bank.demo.rows(MovementChange, MovementChange.movement_id == movement(bank).id)[-1]
    assert last.reason.startswith("Reversed")
    bank.send(camt("N3", entry(bank.today, "SVC-3")))  # the bank sends the money again
    assert (account(bank)["balance"], bank.receipt(), bank.demo.cases("duplicate")) == (ALL_IN, "settled", [])


def test_a_credit_and_its_reversal_in_one_file(bank):  # noqa: F811
    bank.send(camt("N1", undo(bank.today), entry(bank.today)))
    assert (account(bank)["balance"], bank.receipt()) == (OPENING, "open")


def test_73_a_part_is_reversed(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, uetr="U-1")))
    bank.send(camt("N2", undo(bank.today, "REV-1", amount=2 * M, uetr="U-1")))
    flow = bank.demo.flow("EXT-1001")
    assert (account(bank)["balance"], flow.status, flow.remaining) == (15 * M, "open", 2 * M)


def test_75_the_same_reversal_twice_is_undone_once(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today)))
    bank.send(camt("N2", undo(bank.today)))
    found = bank.send(camt("S1", undo(bank.today), kind="camt.053"), "camt.053")
    assert found["already_known"] == 1 and account(bank)["balance"] == OPENING


def test_more_than_the_original_is_a_conflict(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, uetr="U-1")))
    assert reasons(bank.send(camt("N2", undo(bank.today, "REV-1", amount=6 * M, uetr="U-1")))) == ["HELD_CONFLICT"]
    shown = account(bank)
    assert (shown["balance"], shown["held_debits"]) == (ALL_IN, 6 * M)  # and people are warned
    assert not wait_option(bank)["available"] if bank.demo.cases("late_receipt") else True


def test_76_unlinked_reversals(bank):  # noqa: F811
    bank.send(camt("N1", undo(bank.today, "REV-1", amount=M, reference="OLD-1")))
    assert (account(bank)["balance"], len(bank.demo.cases("unusual_cash"))) == (11 * M, 1)
    found = bank.send(camt("N2", undo(bank.today, "REV-2", amount=3 * M, side="CRDT", reference="OLD-2")))
    assert (account(bank)["balance"], reasons(found)) == (11 * M, ["HELD_REVERSAL"])
    assert answer(bank, movement(bank, "REV-2", True), "count").status_code == 200
    assert account(bank)["balance"] == 14 * M


def test_77_a_held_credit_is_reversed(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, value=bank.tomorrow)))
    bank.send(camt("N2", undo(bank.today)))
    shown = account(bank)
    assert (shown["balance"], shown["figures"]["bank_balance"]) == (OPENING, OPENING)
    assert movement(bank).status == "reversed" and bank.web.get("/api/feeds").json()["held"] == []


def test_a_credit_of_yesterday_is_reversed_today(bank):  # noqa: F811
    """The credit may be in the opening balance, so the debit counts, and the question stays right either way."""
    bank.send(camt("N1", entry(bank.yesterday)))
    bank.send(camt("N2", undo(bank.today)))
    assert account(bank)["balance"] == 7 * M
    assert answer(bank, movement(bank), "count").status_code == 200  # it was not in the opening balance
    assert account(bank)["balance"] == OPENING


def test_a_reversed_duplicate_does_not_take_real_cash(bank):  # noqa: F811
    """The duplicate never counted, so the bank taking it back must not lower usable cash."""
    bank.send(camt("N1", entry(bank.today), entry(bank.today, "SVC-2")))
    assert account(bank)["figures"]["under_review"] == 5 * M
    bank.send(camt("N2", undo(bank.today, "SVC-2")))
    shown = account(bank)
    assert (shown["balance"], shown["figures"]["bank_balance"], bank.receipt()) == (ALL_IN, ALL_IN, "settled")
    assert bank.demo.case("duplicate").step == "accepting"
    bank.demo.dismiss("senior", bank.demo.case("duplicate"), "real_money")  # even then, the two cancel out
    assert account(bank)["balance"] == ALL_IN


def test_a_returned_payment_brings_the_cash_back(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, "PAY-1", amount=M, side="DBIT", reference="FEE-1")))
    before = len(bank.demo.cases("unusual_cash"))
    bank.send(camt("N2", undo(bank.today, "PAY-1", amount=M, side="CRDT", reference="FEE-1")))
    assert account(bank)["balance"] == OPENING
    cases = bank.demo.cases("unusual_cash")
    assert "returned" in cases[-1].title and len(cases) == before + 1


def test_82_an_approved_loan_is_reversed(bank):  # noqa: F811
    bank.demo.go("13:30")
    case = late_case(bank)
    bank.demo.propose("treasurer", case, "borrow")
    bank.demo.answer("checker", case)
    loan = bank.demo.rows(Proposal)[-1]
    bank.demo.go("13:40")
    assert (account(bank)["balance"], bank.demo.flow(loan.funding_reference).status) == (14 * M, "settled")
    bank.send(camt("N2", undo(bank.today, "REV-1", amount=2 * M, reference=loan.funding_reference, at="13:40")))
    assert (account(bank)["balance"], bank.demo.flow(loan.funding_reference).status) == (OPENING, "failed")
    assert [r.result for r in bank.demo.rows(ProposalResult)] == ["failed"]
    assert bank.demo.card(case).result["shortfall"] == 2 * M
    bank.demo.propose("treasurer", case, "borrow")
    bank.demo.answer("checker", case)
    assert bank.demo.rows(Proposal)[-1].status == "approved"


def test_mt_reversals_use_the_marks_and_the_banks_reference(bank):  # noqa: F811
    day = f"{bank.today:%y%m%d}{bank.today:%m%d}"
    head = f":20:%s\n:25:{ACCOUNT}\n:28C:%s\n:60F:C{bank.today:%y%m%d}USD0,00\n:61:{day}%s\n"
    bank.send(head % ("A", "1/1", "C5000000,00NTRFEXT-1001//SVC-1"), "mt940")
    assert (movement(bank).servicer_ref, bank.balance()) == ("SVC-1", ALL_IN)
    bank.send(head % ("B", "2/1", "RC5000000,00NTRFEXT-1001//SVC-1"), "mt940")
    assert (account(bank)["balance"], bank.receipt()) == (OPENING, "open")


# --- the statement check ---

def statement(bank, message="S1", opening=11 * M, closing=17 * M, *entries, day=None, extra="") -> str:  # noqa: F811
    day = day or bank.today
    lines = entries or (entry(day, "MRG", amount=M, reference="MRG-9004"), entry(day))
    return camt(message, extra, balance("OPBD", opening, day), balance("CLBD", closing, day), *lines, kind="camt.053")


def states(bank) -> list[tuple]:  # noqa: F811
    return [(s["number"], s["state"]) for s in bank.web.get("/api/statements").json()["statements"]]


def test_25_a_wrong_opening_balance_blocks_accepting_the_risk(bank):  # noqa: F811
    bank.demo.go("13:30")
    only = entry(bank.today, "FEE", amount=1, side="DBIT", reference="FEE-1")
    found = details(bank, statement(bank, "S1", 9 * M, 9 * M - 1, only), "camt.053")
    assert found["statements"][0]["state"] == "failed" and account(bank)["statement"]["state"] == "failed"
    assert not wait_option(bank)["available"] and "statement" in wait_option(bank)["why_not"]
    row = bank.web.get("/api/statements").json()["statements"][0]
    sign_in(bank.web, "treasurer")
    path, body = f"/api/statements/{row['id']}/answer", {"reason": "The bank confirmed it by phone"}
    assert bank.web.post(path, json=body).status_code == 403
    sign_in(bank.web, "senior")
    assert bank.web.post(path, json=body).status_code == 200
    assert bank.web.post(path, json=body).status_code == 409
    assert wait_option(bank)["available"]


def test_a_proven_statement_and_the_last_closing_balance(bank):  # noqa: F811
    old = entry(bank.yesterday, "OLD", amount=M, reference="OLD-1")
    details(bank, statement(bank, "S0", 9 * M, 10 * M, old, day=bank.yesterday), "camt.053")
    assert states(bank) == [("S0", "proven")]
    details(bank, statement(bank, "S1"), "camt.053")  # opens with $11M, but the last one closed with $10M
    assert states(bank)[0] == ("S1", "failed")
    details(bank, statement(bank, "S0-B", 10 * M, 11 * M, old, day=bank.yesterday), "camt.053")
    details(bank, statement(bank, "S2"), "camt.053")
    assert states(bank)[0] == ("S2", "proven") and account(bank)["statement"]["state"] == "proven"


def test_79_a_missing_page(bank):  # noqa: F811
    def page(number, last, *parts):
        return camt("P", f"<ElctrncSeqNb>7</ElctrncSeqNb><StmtPgntn><PgNb>{number}</PgNb><LastPgInd>{last}</LastPgInd>"
                         "</StmtPgntn>", *parts, kind="camt.053").replace("<Id>P</Id>", f"<Id>P{number}</Id>")
    first = entry(bank.today, "MRG", amount=M, reference="MRG-9004")
    one = page(1, "false", balance("OPBD", 11 * M, bank.today), first)
    two = page(2, "true", balance("CLBD", 17 * M, bank.today), entry(bank.today))
    details(bank, one, "camt.053")
    assert states(bank) == [("7", "not_checked")]
    details(bank, two, "camt.053")
    assert states(bank) == [("7", "proven")]


def test_an_mt_statement_is_checked(bank):  # noqa: F811
    day = f"{bank.today:%y%m%d}"
    lines = f":61:{day}{day[2:]}C5000000,00NTRFEXT-1001//SVC-1\n"
    head = f":20:X\n:25:{ACCOUNT}\n:28C:9/1\n:60F:C{day}USD11000000,00\n{lines}:62F:C{day}USD"
    details(bank, head + "15000000,00\n", "mt940")
    assert states(bank) == [("9", "failed")]
    details(bank, (head + "16000000,00\n").replace("9/1", "10/1"), "mt940")
    assert states(bank)[0] == ("10", "proven") and account(bank)["statement"]["state"] == "proven"


# --- figures and answers ---

def test_80_the_three_figures_add_up_on_a_mixed_day(bank):  # noqa: F811
    today = bank.today
    bank.send(camt("N1", entry(today), entry(today, "SVC-2"), entry(today, "PEND", status="PDNG", reference="P-1"),
                   entry(today, "V-1", amount=2 * M, reference="V-1", value=bank.tomorrow),
                   entry(today, "V-2", amount=M, side="DBIT", reference="V-2", value=bank.tomorrow),
                   entry(bank.yesterday, "OLD", amount=7 * M, reference="OLD-1")))
    f = account(bank)["figures"]
    # booked today: 1 + 5 + 5 + 2 - 1. Usable: 1 + 5. The duplicate and the later credit are under review.
    assert f == {"bank_balance": 23 * M, "usable": 17 * M, "under_review": 7 * M, "held_debits": M, "committed": 0}
    bank.send(camt("N2", undo(today)))
    f = account(bank)["figures"]
    assert (f["bank_balance"], f["usable"]) == (18 * M, 12 * M)
    checks = {c["key"]: c["state"] for c in bank.web.get("/api/checks").json()["checks"]}
    assert (checks["balances"], checks["counted_once"]) == ("pass", "pass")


def test_81_a_prior_day_credit_is_added_once(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.yesterday)))
    held = movement(bank)
    assert answer(bank, held, "count", reason=" ").status_code == 400
    assert answer(bank, held, "count", who="checker").status_code == 403
    sign_in(bank.web, "senior")
    shown = bank.web.get(f"/api/entries/{held.id}").json()
    assert next(c for c in shown["answers"] if c["id"] == "count")["usable_after"] == ALL_IN
    assert answer(bank, held, "count").status_code == 200
    assert answer(bank, held, "count", version=shown["version"]).status_code == 409
    shown = account(bank)
    assert (shown["balance"], bank.receipt()) == (ALL_IN, "settled")
    times = [datetime.fromisoformat(p["at"]) for p in shown["past"]]
    assert times == sorted(times)  # money of yesterday is on the chart from the start of today


def test_an_unclear_date_needs_the_date(bank):  # noqa: F811
    bank.send(camt("N1", entry(None)))
    held = movement(bank)
    assert held.date_state == "HELD_UNCLEAR" and answer(bank, held, "date").status_code == 400
    assert answer(bank, held, "not_sure").status_code == 200 and account(bank)["balance"] == OPENING
    assert answer(bank, held, "date", booking_date=str(bank.yesterday)).status_code == 200
    assert movement(bank).date_state == "HELD_PRIOR_DAY" and account(bank)["balance"] == OPENING
    bank.send(camt("N2", entry(None, "SVC-2")))
    assert answer(bank, movement(bank, "SVC-2"), "date", booking_date=str(bank.today)).status_code == 200
    assert account(bank)["balance"] == ALL_IN


def test_a_critical_case_needs_the_senior(bank):  # noqa: F811
    bank.demo.go("13:30")
    assert late_case(bank).critical
    bank.send(camt("N1", entry(bank.yesterday)))
    assert answer(bank, movement(bank), "count", who="analyst").status_code == 403
    assert answer(bank, movement(bank), "count", who="senior").status_code == 200


def test_the_value_date_answer_also_ends_its_case(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, value=bank.tomorrow)))
    move_clock(at_local(bank.tomorrow, "00:15"))
    assert bank.demo.case("unusual_cash").step != "closed"
    assert answer(bank, movement(bank), "ignore").status_code == 200
    assert bank.demo.case("unusual_cash").step == "closed" and account(bank)["figures"]["under_review"] == 0


def test_the_entry_list_filters_searches_and_pages(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today), entry(bank.yesterday, "OLD-7", amount=7 * M, reference="OLD-1")))
    bank.send(camt("N2", undo(bank.today)))

    def found(**filters):
        view = bank.web.get("/api/entries", params=filters).json()
        return [e["reference"] for e in view["entries"]], view["total"]
    assert found(state="needs_answer") == (["OLD-1"], 1)
    assert found(search="old-7") == (["OLD-1"], 1) and found(search="100%_") == ([], 0)
    assert found(state="reversed", direction="in") == (["EXT-1001"], 1)
    assert found(min_amount=6 * M, account=ACCOUNT) == (["OLD-1"], 1)
    refs, total = found(page_size=1, page=2, sort="amount")
    assert len(refs) == 1 and total > 2
    assert bank.web.get("/api/entries", params={"page_size": 201}).status_code == 422
    shown = bank.web.get(f"/api/entries/{movement(bank).id}").json()
    assert shown["reversed_by"][0]["amount"] == 5 * M and shown["history"] and "<Ntry>" in shown["raw"]
    assert bank.web.get("/api/entries/99999").status_code == 404


def test_free_text_cannot_make_a_credit_usable(bank):  # noqa: F811
    """The word "Unscheduled" is trusted only on accounts that have unscheduled cash."""
    bank.send(camt("N1", entry(bank.today, amount=50 * M, reference="ODD-1", info="Unscheduled")))
    assert account(bank)["balance"] == OPENING and len(bank.demo.cases("unusual_cash")) == 1


def test_the_simulated_bank_sends_its_own_references(demo):
    demo.play("duplicate_credit").go("14:00")
    rows = demo.rows(Movement)
    assert rows and all(m.servicer_ref and m.entry_key and m.bank_status == "BOOK" for m in rows)
    assert len(demo.cases("duplicate")) == 1


def test_a_reset_clears_the_files_and_statements(bank):  # noqa: F811
    from app.setup import new_demo_day
    details(bank, statement(bank), "camt.053")
    new_demo_day()
    assert bank.demo.rows(Statement) == [] and bank.demo.rows(ReceiptHistory, ReceiptHistory.amount == Decimal(1)) == []


# --- the paths between the numbered tests ---

def shown_effect(bank, row, words) -> float:  # noqa: F811
    sign_in(bank.web, "senior")
    return next(a for a in bank.web.get(f"/api/entries/{row.id}").json()["answers"] if a["id"] == words)["usable_after"]


def test_a_csv_row_that_the_bank_already_sent_is_not_counted_again(bank):  # noqa: F811
    from app.api.v1.facts.services.readers.file_upload import load_file
    bank.send(camt("N1", entry(bank.today)))
    rows = ("bank_reference,reference,account,counterparty,direction,amount,currency,date,time\n"
            f"SVC-1,EXT-1001,{ACCOUNT},Marlow Savings,in,5000000.00,USD,{bank.today},12:50\n")
    found = load_file("bank_movements", "a.csv", rows.encode(), "1,234.56")
    assert (found["problems"], found["saved"], found["new"], found["already_known"]) == ([], True, 0, 1)
    assert (account(bank)["balance"], bank.demo.cases("duplicate")) == (ALL_IN, [])


def test_a_part_of_a_held_credit_is_reversed_and_the_rest_counts_later(bank):  # noqa: F811
    bank.send(camt("N1", entry(bank.today, uetr="U-1", value=bank.tomorrow)))
    bank.send(camt("N2", undo(bank.today, "REV-1", amount=2 * M, uetr="U-1")))
    shown = account(bank)["figures"]
    assert (shown["usable"], shown["under_review"], shown["bank_balance"]) == (OPENING, 3 * M, 15 * M)


@pytest.mark.parametrize("words", ["count", "ignore"])
@pytest.mark.parametrize("kind", ["prior", "copy", "conflict", "reversal"])
def test_the_effect_that_is_shown_is_the_effect_that_happens(bank, kind, words):  # noqa: F811
    today = bank.today
    if kind == "prior":
        bank.send(camt("N1", entry(bank.yesterday)))
    elif kind == "copy":
        bank.send(camt("N1", entry(today)))
        bank.send(camt("S1", entry(today, None), kind="camt.053"), "camt.053")
    elif kind == "conflict":
        bank.send(camt("N1", entry(today)))
        bank.send(camt("S1", entry(today, amount=4 * M), kind="camt.053"), "camt.053")
    else:
        bank.send(camt("N1", undo(today, "REV-2", amount=3 * M, side="CRDT", reference="OLD-2")))
    held = bank.demo.rows(Movement, Movement.status == "held")[0]
    promised = shown_effect(bank, held, words)
    assert answer(bank, held, words).status_code == 200
    assert account(bank)["balance"] == promised


# --- migration 0007 ---

def test_0007_stops_while_new_rules_are_in_use_and_works_when_not(bank):  # noqa: F811
    from alembic import command
    from alembic.config import Config

    from app.setup import new_demo_day, upgrade_tables
    config = Config("alembic.ini")
    bank.send(camt("N1", entry(bank.today, status="PDNG")))
    with session_scope() as session:
        version = session.scalar(text("SELECT version_num FROM clem.alembic_version"))
    try:
        with pytest.raises(RuntimeError, match="undo stopped"):
            command.downgrade(config, "0006")
        with session_scope() as session:
            assert session.scalar(text("SELECT version_num FROM clem.alembic_version")) == version
        new_demo_day()
        before = [(m.id, m.status, m.amount) for m in bank.demo.rows(Movement)]
        command.downgrade(config, "0006")
        upgrade_tables()
        assert [(m.id, m.status, m.amount) for m in bank.demo.rows(Movement)] == before
        with session_scope() as session:  # empty references stay empty. Nothing is guessed
            assert session.scalar(select(Movement.servicer_ref).limit(1)) is None
    finally:
        upgrade_tables()
