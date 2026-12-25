"""Spec 1.6: a file with one mistake changes nothing, and a good file works like any other bank data."""
from decimal import Decimal

import pytest

from app.api.v1.facts.services.readers.file_upload import check_file, load_file
from app.api.v1.facts.services.readers.upload.columns import KINDS
from app.api.v1.facts.services.readers.upload.samples import sample
from app.models import Event, ExpectedFlow, Movement, QuarantineRow
from tests.flows.test_api import client, sign_in  # noqa: F401

US = "1,234.56"


@pytest.fixture
def today(demo):
    return demo.at("12:30").date().isoformat()


def _file(kind, *rows):
    names = [c.name for c in KINDS[kind]]
    return "\n".join([",".join(names), *(",".join(f'"{r.get(n, "")}"' for n in names) for r in rows)]).encode()


def _flow(today, **changes):
    return {"reference": "UPL-1", "account": "NOSTRO-USD-1", "counterparty": "Juniper Bank", "direction": "in",
            "kind": "Loan repayment", "amount": "1,000.00", "currency": "USD", "date": today, "time": "13:00"} | changes


def _move(today, **changes):
    return {"bank_reference": "B-1", "reference": "UPL-1", "account": "NOSTRO-USD-1", "direction": "in",
            "amount": "1000", "currency": "USD", "date": today, "time": "12:20"} | changes


def _fixes(kind, *rows):
    answer = check_file(kind, "a.csv", _file(kind, *rows), US)
    return [(p["row"], p["column"], p["fix"]) for p in answer["problems"]]


@pytest.mark.parametrize("ending", ["csv", "xlsx"])
@pytest.mark.parametrize("clock", ["12:30", "23:30"])
def test_the_samples_load_and_loading_twice_counts_once(demo, ending, clock):
    demo.go(clock)
    for kind, table in (("expected_flows", ExpectedFlow), ("bank_movements", Movement)):
        before = len(demo.rows(table))
        data = sample(kind, ending, demo.at(clock))
        checked = check_file(kind, f"a.{ending}", data, US)
        assert (checked["problems"], checked["new"], checked["saved"]) == ([], 2, False)
        assert len(demo.rows(table)) == before
        assert load_file(kind, f"a.{ending}", data, US)["saved"]
        again = load_file(kind, f"a.{ending}", data, US)
        assert (again["new"], again["already_known"]) == (0, 2) and len(demo.rows(table)) == before + 2
    assert demo.flow("UPL-1001").status == "settled"  # the two samples belong together


def test_one_bad_row_waits_and_the_good_rows_load(demo, today):
    """Phase 6 changed this. Before, one bad row stopped the whole file."""
    data = _file("expected_flows", _flow(today), _flow(today, reference="UPL-2", amount="1.000,00"))
    answer = load_file("expected_flows", "a.csv", data, US)
    assert answer["saved"] and (answer["problem_count"], answer["new"], answer["quarantined"]) == (1, 1, 1)
    assert answer["problems"][0] | {"fix": ""} == {"row": 3, "column": "amount", "value": "1.000,00", "fix": ""}
    assert [f.reference for f in demo.rows(ExpectedFlow, ExpectedFlow.reference.like("UPL%"))] == ["UPL-1"]
    assert [e.message_id for e in demo.rows(Event, Event.source == "uploaded file")] == ["flow:UPL-1"]
    waiting = demo.rows(QuarantineRow)
    assert [(q.line, q.values["reference"], q.accounts, q.state) for q in waiting] == [
        (3, "UPL-2", ["NOSTRO-USD-1"], "waiting")]


def test_a_file_with_only_wrong_rows_is_refused(demo, today):
    """Then the number format or the kind of file is wrong, so hundreds of rows must not wait."""
    data = _file("expected_flows", _flow(today, amount="1.000,00"), _flow(today, reference="UPL-2", amount="2.000,00"))
    answer = load_file("expected_flows", "a.csv", data, US)
    assert (answer["saved"], answer["refused"], answer["problem_count"]) == (False, True, 2)
    assert not demo.rows(QuarantineRow) and not demo.rows(Event, Event.source == "uploaded file")


@pytest.mark.parametrize(("change", "column", "words"), [
    ({"reference": ""}, "reference", "empty"), ({"reference": "=A1"}, "reference", "Formulas"),
    ({"reference": "x" * 61}, "reference", "too long"), ({"reference": "clem-1-FUND-1"}, "reference", "belong to CLEM"),
    ({"reference": "KST-88210"}, "reference", "already has"), ({"account": "X"}, "account", "NOSTRO-USD-1"),
    ({"counterparty": "Kestrel"}, "counterparty", "Kestrel Bank"), ({"direction": "both"}, "direction", "in or out"),
    ({"kind": "Funding"}, "kind", "two people"), ({"amount": "0"}, "amount", "more than zero"),
    ({"currency": "EUR"}, "currency", "Write USD"), ({"date": "31/12/2026"}, "date", "year first"),
    ({"date": "2020-01-01"}, "date", "one day at a time"), ({"time": "1pm"}, "time", "24 hours"),
    ({"fixed_deadline": "maybe"}, "fixed_deadline", "yes or no"), ({"late_charge": "5"}, "late_charge", "Only money"),
    ({"direction": "out", "time": "12:00"}, "time", "already passed"),
])
def test_every_mistake_says_where_it_is_and_how_to_fix_it(today, change, column, words):
    problems = _fixes("expected_flows", _flow(today, **change))
    assert len(problems) == 1 and problems[0][:2] == (2, column) and words in problems[0][2]


def test_all_mistakes_are_listed_at_once(today):
    found = _fixes("expected_flows", _flow(today, amount="x", currency="EUR"), _flow(today, time="late"))
    assert [(row, column) for row, column, _ in found] == [
        (2, "amount"), (2, "currency"), (3, "time"), (3, "reference")]


def test_a_movement_in_the_future_or_changed_later_is_refused(demo, today):
    assert "future" in _fixes("bank_movements", _move(today, time="12:31"))[0][2]
    load_file("bank_movements", "a.csv", _file("bank_movements", _move(today)), US)
    assert "other values" in _fixes("bank_movements", _move(today, amount="2000"))[0][2]


def test_an_uploaded_receipt_that_does_not_come_opens_a_case(demo, today):
    big = _flow(today, reference="UPL-9", amount="5,000,000", time="12:45")
    load_file("expected_flows", "a.csv", _file("expected_flows", big), US)
    demo.go("13:05")
    assert any("Juniper" in c.title for c in demo.cases("late_receipt"))


def test_the_simulated_bank_pays_an_uploaded_payment(demo, today):
    out = _flow(today, reference="UPL-8", direction="out", time="13:10", amount="1000", late_charge="50")
    load_file("expected_flows", "a.csv", _file("expected_flows", out), US)
    assert demo.flow("UPL-8").late_charge == Decimal(50)
    demo.go("13:15")
    assert demo.flow("UPL-8").status == "settled"


def test_the_web_addresses(client, today):  # noqa: F811
    choices = {"kind": "expected_flows", "number_format": US, "name": "a.csv"}
    sign_in(client, "treasurer")
    assert client.post("/api/uploads/check", params=choices, content=b"x").status_code == 403
    sign_in(client, "dataowner")
    sent = client.get("/api/uploads/samples/expected_flows.xlsx")
    assert "clem_expected_flows.xlsx" in sent.headers["content-disposition"]
    excel = choices | {"name": "a.xlsx"}
    assert client.post("/api/uploads/load", params=excel, content=sent.content).json()["new"] == 2
    assert client.get("/api/uploads/samples/other.csv").status_code == 404
    assert client.post("/api/uploads/check", params=choices, content=b"0" * 6_000_000).json()["code"] == "bad_file"
    wrong = choices | {"kind": "x"}
    assert client.post("/api/uploads/check", params=wrong, content=b"x").json()["code"] == "bad_choice"
