"""Phase 4, matching: tests 26 to 31 and 83 to 85 (docs/specs/clem-phases-4-5-7-spec.md).

The same clean day as Phase 3: USD Custody starts at $12M and waits for $5M from Marlow Savings (EXT-1001).
"""
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import session_scope
from app.models import Match, Movement, MovementChange
from app.worker.engine import move_clock
from tests.flows.clean_day import ACCOUNT, start_clean_day
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.flows.test_bank_dates import ALL_IN, OPENING, Bank, bank  # noqa: F401
from tests.flows.test_reliable_cash import M, account, camt, entry, movement

UETR = "eb6305c9-1f7f-49de-aed0-16487c27b42d"


def send(bank, *lines, message="N1"):  # noqa: F811
    return bank.send(camt(message, *lines))


def matches(bank, status="confirmed", reference="EXT-1001") -> list[Match]:  # noqa: F811
    return bank.demo.rows(Match, Match.status == status, Match.expected_id == bank.demo.flow(reference).id)


def under_review(bank) -> float:  # noqa: F811
    return account(bank)["figures"]["under_review"]


def answer(bank, match, approve=True, reason="Checked with the bank", who="analyst"):  # noqa: F811
    sign_in(bank.web, who)
    return bank.web.post(f"/api/matches/{match.id}/answer", json={"approve": approve, "reason": reason})


def plan_day(demo, client, *plan) -> Bank:  # noqa: F811
    """The clean day with another plan. Each line: reference, bank, direction, amount, time, fixed deadline."""
    start_clean_day(demo, plan)
    demo.go("13:00")
    sign_in(client, "dataowner")
    return Bank(demo, client)


# --- strong rules and amounts ---

def test_26_two_parts_of_one_receipt(bank):  # noqa: F811
    send(bank, entry(bank.today, "A", 2_500_000), entry(bank.today, "B", 2_500_000))
    assert (account(bank)["balance"], bank.receipt(), under_review(bank)) == (ALL_IN, "settled", 0)
    assert bank.demo.cases("duplicate") == bank.demo.cases("overpayment") == []
    assert [m.amount for m in matches(bank)] == [2_500_000, 2_500_000]


def test_27_a_bank_fee_is_a_charge_and_not_a_late_receipt(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=4_999_975))
    assert (account(bank)["balance"], bank.receipt()) == (16_999_975, "settled")
    flow, found = bank.demo.flow("EXT-1001"), matches(bank)[0]
    assert (flow.charge_amount, flow.remaining, found.rule_code, found.amount) == (25, 0, "bank_charge", 4_999_975)
    assert "$25" in found.reason
    assert not [c for c in bank.demo.cases("late_receipt") if c.step not in ("accepting", "closed")]
    send(bank, entry(bank.today, "SVC-2", 25), message="N2")  # the missing $25 comes after all
    assert (account(bank)["balance"], bank.demo.flow("EXT-1001").charge_amount) == (ALL_IN, 0)
    send(bank, entry(bank.today, "SVC-3", 4_999_975), message="N3")  # but the same credit again never counts
    assert (account(bank)["balance"], len(bank.demo.cases("duplicate"))) == (ALL_IN, 1)


@pytest.mark.parametrize(("amount", "left"), [(4_999_950, 0), (4_999_949, 51)])
def test_the_fee_limit_is_fifty_dollars_for_a_receipt(bank, amount, left):  # noqa: F811
    send(bank, entry(bank.today, amount=amount))
    assert bank.demo.flow("EXT-1001").remaining == left


def test_a_tiny_credit_never_closes_a_small_receipt(demo, client):  # noqa: F811
    bank = plan_day(demo, client, ("EXT-1001", "Marlow Savings", "in", "40.00", "12:45", "no"))  # noqa: F811
    send(bank, entry(bank.today, amount=1))
    assert (bank.demo.flow("EXT-1001").remaining, bank.receipt()) == (39, "open")


def test_28_only_the_expected_part_of_a_big_credit_is_usable(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=50 * M))
    assert (account(bank)["balance"], under_review(bank), bank.receipt()) == (ALL_IN, 45 * M, "settled")
    case = bank.demo.case("overpayment")
    assert "$45M" in case.title and matches(bank)[0].amount == 5 * M
    shown = bank.web.get(f"/api/entries/{movement(bank).id}").json()
    assert (shown["applied"], shown["excess"], shown["matches"][0]["rule_code"]) == (5 * M, 45 * M, "reference")
    listed = bank.web.get("/api/entries?state=under_review").json()["entries"]
    assert [e["id"] for e in listed] == [movement(bank).id]
    assert bank.web.get("/api/checks").json()["checks"][0]["state"] == "pass"
    assert account(bank)["past"][-1]["balance"] == ALL_IN  # the chart agrees


def test_29_the_same_credit_twice_is_one_duplicate(bank):  # noqa: F811
    send(bank, entry(bank.today, "A"), entry(bank.today, "B"))
    assert (account(bank)["balance"], under_review(bank), len(bank.demo.cases("duplicate"))) == (ALL_IN, 5 * M, 1)
    assert bank.demo.cases("overpayment") == []


def test_an_excess_that_equals_an_earlier_part_is_a_duplicate(bank):  # noqa: F811
    send(bank, entry(bank.today, "A", 2 * M))
    send(bank, entry(bank.today, "B", 5 * M), message="N2")
    assert (account(bank)["balance"], under_review(bank)) == (ALL_IN, 2 * M)
    assert len(bank.demo.cases("duplicate")) == 1 and bank.demo.cases("overpayment") == []


def test_more_money_after_a_paid_receipt_is_an_overpayment(bank):  # noqa: F811
    send(bank, entry(bank.today, "A"))
    send(bank, entry(bank.today, "B", 7 * M), message="N2")
    assert (account(bank)["balance"], under_review(bank)) == (ALL_IN, 7 * M)
    assert bank.demo.case("overpayment") and bank.demo.cases("duplicate") == bank.demo.cases("unusual_cash") == []


@pytest.mark.parametrize("word", ["NOTPROVIDED", "NONREF", "none", "Unknown", "N/A", "000000"])
def test_31_a_word_for_no_reference_never_matches(demo, client, word):  # noqa: F811
    bank = plan_day(demo, client, (word, "Marlow Savings", "in", "5000000.00", "12:45", "no"))  # noqa: F811
    send(bank, entry(bank.today, amount=3 * M, reference=word))
    assert (bank.demo.flow(word).settled_amount, account(bank)["balance"]) == (0, OPENING)


def test_a_cleaned_reference_matches_and_the_original_stays(bank):  # noqa: F811
    send(bank, entry(bank.today, reference="ext 1001"))
    assert (account(bank)["balance"], matches(bank)[0].rule_code) == (ALL_IN, "clean_reference")
    assert movement(bank).reference == "ext 1001"


def test_two_receipts_with_the_same_cleaned_reference_are_only_suggested(demo, client):  # noqa: F811
    bank = plan_day(demo, client, *((ref, "Marlow Savings", "in", "5000000.00", "12:45", "no")  # noqa: F811
                                    for ref in ("EXT-1001", "EXT1001")))
    send(bank, entry(bank.today, reference="ext/1001"))
    assert account(bank)["balance"] == OPENING and len(bank.demo.rows(Match, Match.status == "suggested")) == 2
    send(bank, entry(bank.today, "SVC-2", reference="EXT1001"), message="N2")  # the exact reference still wins
    assert bank.demo.flow("EXT1001").status == "settled"


@pytest.fixture
def with_uetr(bank):  # noqa: F811
    with session_scope() as session:
        session.execute(text("UPDATE clem.expected_flow SET uetr = :u WHERE reference = 'EXT-1001'"), {"u": UETR})
    return bank


def test_the_uetr_comes_first(with_uetr):
    bank = with_uetr  # noqa: F811
    send(bank, entry(bank.today, reference="SOMETHING ELSE", uetr=UETR.upper()))
    assert (account(bank)["balance"], matches(bank)[0].rule_code) == (ALL_IN, "uetr")


def test_a_uetr_and_a_reference_that_disagree_need_a_person(with_uetr):
    bank = with_uetr  # noqa: F811
    send(bank, entry(bank.today, reference="EXT-1002", uetr=UETR))
    assert (account(bank)["balance"], bank.receipt()) == (OPENING, "open")
    assert len(bank.demo.rows(Match, Match.status == "suggested")) == 2


def test_the_plan_file_can_have_a_uetr(demo, client):  # noqa: F811
    start_clean_day(demo)
    sign_in(client, "dataowner")
    head = "reference,account,counterparty,direction,kind,amount,currency,date,time,fixed_deadline,late_charge,uetr"
    row = f"EXT-9,{ACCOUNT},Marlow Savings,in,Trade,5000000.00,USD,{demo.at('12:00').date()},16:00,no,,"
    ask = "/api/uploads/load?kind=expected_flows&number_format=1,234.56&name=a.csv"
    assert "UETR" in client.post(ask, content=f"{head}\n{row}abc").json()["problems"][0]["fix"]
    assert client.post(ask, content=f"{head}\n{row}{UETR}").json()["saved"]
    assert demo.flow("EXT-9").uetr == UETR


# --- suggestions never change cash ---

def test_30_and_85_one_credit_fits_two_receipts(demo, client):  # noqa: F811
    bank = plan_day(demo, client, *((ref, "Marlow Savings", "in", "5000000.00", "12:45", "no")  # noqa: F811
                                    for ref in ("EXT-1001", "EXT-1003")))
    send(bank, entry(bank.today, reference="NOTPROVIDED"))
    found = bank.demo.rows(Match, Match.status == "suggested")
    assert (len(found), account(bank)["balance"], under_review(bank)) == (2, OPENING, 5 * M)
    shown = bank.web.get(f"/api/entries/{movement(bank).id}").json()
    assert [m["expected"] for m in shown["matches"]] == ["EXT-1001", "EXT-1003"]
    assert all(m["reason"] and m["status"] == "suggested" for m in shown["matches"])
    assert answer(bank, found[1]).status_code == 200
    assert (account(bank)["balance"], bank.receipt(), bank.demo.flow("EXT-1003").status) == (ALL_IN, "open", "settled")
    assert bank.demo.rows(Match, Match.status == "suggested") == []  # the other one is closed with it


@pytest.mark.parametrize("reference", ["PAYMENT EXT-1001", "EXT-1001/ABC"])
def test_a_longer_reference_is_only_a_suggestion(bank, reference):  # noqa: F811
    send(bank, entry(bank.today, reference=reference, at="08:30"))
    assert (account(bank)["balance"], matches(bank, "suggested")[0].rule_code) == (OPENING, "short_reference")


def test_a_short_reference_or_another_amount_proves_nothing(bank):  # noqa: F811
    send(bank, entry(bank.today, reference="1001", at="08:30"), entry(bank.today, "S2", 4 * M, reference="1001X",
                                                                      at="08:30"))
    assert matches(bank, "suggested") == []


def test_parts_that_come_one_after_the_other_are_suggested_together(bank):  # noqa: F811
    send(bank, entry(bank.today, "A", 2 * M, reference=None))
    assert matches(bank, "suggested") == [] and bank.demo.case("unusual_cash")
    send(bank, entry(bank.today, "B", 3 * M, reference=None), message="N2")
    found = matches(bank, "suggested")
    assert (sorted(m.amount for m in found), {m.rule_code for m in found}) == ([2 * M, 3 * M], {"parts"})
    assert (account(bank)["balance"], under_review(bank)) == (OPENING, 5 * M)
    for match in found:
        assert answer(bank, match).status_code == 200
    assert (account(bank)["balance"], bank.receipt()) == (ALL_IN, "settled")
    assert bank.demo.case("unusual_cash").step == "accepting"


def test_an_answer_counts_once_and_needs_a_reason_to_refuse(bank):  # noqa: F811
    send(bank, entry(bank.today, reference=None))
    found = matches(bank, "suggested")[0]
    assert answer(bank, found, who="checker").status_code == 403
    assert answer(bank, found, approve=False, reason="").status_code == 400
    assert answer(bank, found).status_code == 200
    assert answer(bank, found).status_code == 409 and answer(bank, found, approve=False).status_code == 409
    assert account(bank)["balance"] == ALL_IN
    saved = matches(bank)[0]
    assert (saved.answered_by, saved.answer_reason) == ("Asha Menon", "Checked with the bank")


def test_when_a_receipt_is_paid_other_suggestions_for_it_end(bank):  # noqa: F811
    send(bank, entry(bank.today, "A", reference=None), entry(bank.today, "B", reference=None))
    first, second = matches(bank, "suggested")
    assert answer(bank, first).status_code == 200
    assert (account(bank)["balance"], under_review(bank)) == (ALL_IN, 5 * M)
    assert matches(bank, "suggested") == [] and movement(bank, "B").status == "unexpected"
    assert bank.demo.case("unusual_cash").movement_id == movement(bank, "B").id


# --- money that is held ---

def test_83_an_excess_never_pays_another_receipt_by_itself(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=16 * M))  # $11M too much, exactly what EXT-1002 waits for
    move_clock(bank.demo.at("16:00"))
    assert (under_review(bank), bank.demo.flow("EXT-1002").status) == (11 * M, "open")


def test_a_person_can_count_the_excess_once(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=8 * M))
    bank.demo.dismiss("treasurer", bank.demo.case("overpayment"), "real_money")
    assert (account(bank)["balance"], under_review(bank)) == (OPENING + 8 * M, 0)
    assert bank.demo.case("overpayment").step == "closed"
    history = bank.demo.rows(MovementChange, MovementChange.movement_id == movement(bank).id)[-1]
    assert "$3M" in history.reason and history.by == bank.demo.users["treasurer"].name


def test_a_large_excess_needs_the_senior(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=50 * M))
    case = bank.demo.case("overpayment")
    sign_in(bank.web, "treasurer")
    body = {"reason_code": "real_money", "reason": "The bank says it is ours"}
    assert bank.web.post(f"/api/cases/{case.id}/dismiss", json=body).status_code == 403
    assert account(bank)["balance"] == ALL_IN
    sign_in(bank.web, "senior")
    assert bank.web.post(f"/api/cases/{case.id}/dismiss", json=body).status_code == 200
    assert account(bank)["balance"] == OPENING + 50 * M


def test_an_excess_that_goes_back_never_counts(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=50 * M))
    case = bank.demo.case("overpayment")
    sign_in(bank.web, "treasurer")
    assert bank.web.post(f"/api/cases/{case.id}/finish", json={"note": "The bank takes it back"}).status_code == 200
    assert (account(bank)["balance"], under_review(bank)) == (ALL_IN, 45 * M)


def test_a_loan_that_is_too_large_counts_only_for_the_approved_amount(demo):
    from app.models import SimEvent
    from app.worker.engine import changing
    demo.go("13:30")
    case = demo.case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    with changing() as session:
        event = session.query(SimEvent).filter(SimEvent.label == "CLEM-1-FUND-1").one()
        event.payload = {**event.payload, "amount": "4000000"}
    demo.go("13:45")
    assert demo.flow("CLEM-1-FUND-1").status == "settled"
    paid = demo.rows(Movement, Movement.reference == "CLEM-1-FUND-1")[0]
    assert (paid.excess_amount, demo.case("overpayment").movement_id) == (1 * M, paid.id)


# --- reversals of matched money ---

def test_84_a_partial_reversal_opens_only_its_part(bank):  # noqa: F811
    send(bank, entry(bank.today))
    send(bank, entry(bank.today, amount=2 * M, side="DBIT", reversal=True), message="N2")
    assert (account(bank)["balance"], bank.demo.flow("EXT-1001").remaining) == (15 * M, 2 * M)


def test_a_reversal_takes_the_excess_first(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=50 * M))
    send(bank, entry(bank.today, amount=45 * M, side="DBIT", reversal=True), message="N2")
    assert (account(bank)["balance"], under_review(bank), bank.receipt()) == (ALL_IN, 0, "settled")
    assert bank.demo.case("overpayment").step == "accepting"


def test_a_reversal_larger_than_the_excess_opens_the_rest(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=8 * M))
    send(bank, entry(bank.today, amount=4 * M, side="DBIT", reversal=True), message="N2")
    assert (account(bank)["balance"], under_review(bank)) == (16 * M, 0)
    assert bank.demo.flow("EXT-1001").remaining == 1 * M


def test_money_that_counted_by_answer_and_is_reversed_leaves_again(bank):  # noqa: F811
    send(bank, entry(bank.today, amount=8 * M))
    bank.demo.dismiss("treasurer", bank.demo.case("overpayment"), "real_money")
    send(bank, entry(bank.today, amount=8 * M, side="DBIT", reversal=True), message="N2")
    assert (account(bank)["balance"], under_review(bank), bank.receipt()) == (OPENING, 0, "open")


# --- settings and the database ---

def test_the_fee_limit_and_the_clearing_limit_are_settings(bank):  # noqa: F811
    rows = {s["key"]: s for s in bank.web.get("/api/settings").json()["settings"]}
    assert (rows["fee_limit"]["value"], rows["clearing_failure_limit"]["value"]) == (50, 0)


def test_the_database_refuses_an_impossible_excess(bank):  # noqa: F811
    send(bank, entry(bank.today))
    with pytest.raises(IntegrityError), session_scope() as session:
        session.execute(text("UPDATE clem.movement SET excess_amount = amount + 1"))
    assert Decimal(0) == movement(bank).excess_amount


def test_0008_stops_while_money_is_held_and_works_when_not(bank):  # noqa: F811
    from alembic import command
    from alembic.config import Config

    from app.setup import new_demo_day, upgrade_tables
    config = Config("alembic.ini")
    send(bank, entry(bank.today, amount=50 * M))
    try:
        with pytest.raises(RuntimeError, match="undo stopped"):
            command.downgrade(config, "0007")
        assert account(bank)["balance"] == ALL_IN
        new_demo_day()
        before = [a["figures"] for a in bank.web.get("/api/position").json()["accounts"]]
        command.downgrade(config, "0007")
        upgrade_tables()
        assert [a["figures"] for a in bank.web.get("/api/position").json()["accounts"]] == before
    finally:
        upgrade_tables()
