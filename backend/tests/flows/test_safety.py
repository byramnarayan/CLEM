"""Phase 7, safety: tests 41, 90, 91 and 92 (docs/specs/clem-phases-4-5-7-spec.md)."""
import io
import json

from openpyxl import load_workbook
from sqlalchemy import text

from app.api.v1.agent.services.investigator import RULES, investigate
from app.api.v1.agent.services.masking import NameMask
from app.api.v1.agent.services.replies import read_reply
from app.api.v1.agent.services.tools.snapshot import take_snapshot
from app.core.config import get_settings
from app.core.database import session_scope
from app.main import app
from app.models import AppState, BankMessage, DecisionCard, Event, Movement, SimEvent
from app.setup import new_demo_day
from tests.flows.test_agent import READS, PretendModel
from tests.flows.test_api import client, sign_in  # noqa: F401
from tests.flows.test_planner import Desk
from tests.flows.test_reliable_cash import M, camt, entry

UETR = "eb6305c9-1f7f-49de-aed0-16487c27b42d"


# --- the mask alone ---

def test_every_kind_of_name_and_number_is_hidden():
    mask = NameMask(["Kestrel Bank"], ["KST-88210", "88210"], ["NOSTRO-USD-1", "USD Nostro"], ["Tara Dsouza"])
    real = (f"Kestrel Bank, or KESTREL BANK, or Kestrel: KST-88210 (kst-88210) on USD Nostro, NOSTRO-USD-1. Tracking "
            f"{UETR}, IBAN GB29NWBK60161331926819, SWIFT KSTRUS33. Ask Tara Dsouza.")
    hidden = mask.hide(real)
    for secret in ("estrel", "ESTREL", "88210", "NOSTRO", "Nostro", UETR, "GB29", "KSTRUS33", "Tara"):
        assert secret not in hidden, (secret, hidden)
    assert mask.hide(hidden) == hidden  # safe to run twice
    assert mask.show(hidden).count("KST-88210") == 2 and UETR in mask.show(hidden)


def test_amounts_times_and_our_own_record_ids_stay():
    mask = NameMask(["Our bank"], ["1", "13", "6", "00"])
    same = "FL-3 and CARD-1.2: $6M, 1,250.50, due 13:00, EV-123456, HIST-12, 31_to_90_minutes"
    assert mask.hide(same) == same


def test_a_code_that_nobody_gave_stays_a_code():
    assert NameMask(["Kestrel Bank"]).show("Bank Z and REF-Q") == "Bank Z and REF-Q"


# --- test 41 and 92: what really goes to the AI service ---

def _real_values() -> set[str]:
    """Everything in the database that names a bank, an account, a person or a payment."""
    with session_scope() as session:
        found = set()
        for table, columns in (("counterparty", ("name", "clearing_agent")), ('"user"', ("name",)),
                               ("account", ("code", "name", "correspondent")), ("expected_flow", ("reference", "uetr")),
                               ("movement", ("reference", "servicer_ref", "uetr", "end_to_end_id"))):
            for column in columns:
                found |= {v for v in session.scalars(text(f"SELECT {column} FROM clem.{table}")) if v}
    return found


def test_41_an_ai_request_has_no_real_reference_or_name(demo, client):  # noqa: F811
    demo.go("13:30")
    sign_in(client, "dataowner")
    line = entry(demo.at("12:00").date(), amount=1_234_567, reference="SECRET-77", uetr=UETR)
    assert client.post("/api/bank-files", json={"format": "camt.054", "source": "Meridian Bank", "text": camt(
        "N1", line, account="NOSTRO-USD-1")}).is_success
    demo.play("bank_reply")
    shot = take_snapshot(demo.case().id)
    shot.good_examples = [{"cause": "KST-88210 from Kestrel Bank was late, see " + UETR}]
    model = PretendModel(*READS, ("get_account_movements", {}), ("submit_report", {"cause": "", "claims": []}))
    investigate(shot, model)
    assert len(model.sent) == 4
    sent = json.dumps([m for text_ in model.sent for m in json.loads(text_)[1:]])
    leaked = {v for v in _real_values() if v.lower() in sent.lower() and v != "Our bank"}
    assert leaked == set()
    assert UETR not in sent and "REF-" in sent and "Bank A" in sent
    assert not any(v in RULES for v in _real_values() - {"Our bank"})


def test_a_bank_reply_is_hidden_too(demo):
    demo.go("13:30").play("bank_reply")
    seen = []

    class Reader:
        def chat(self, model, messages, seconds, **options):
            seen.append(messages[1]["content"])
            return {"content": '{"category": "compliance_hold"}'}
    from app.api.v1.agent.services.masking import full_mask
    shot = take_snapshot(demo.case().id)
    text_ = demo.rows(BankMessage)[0].text
    assert "KST-88210" in text_
    assert read_reply(text_, full_mask(shot.day.reference, shot.references), Reader())[0] == "compliance_hold"
    assert "KST-88210" not in seen[0] and "Kestrel" not in seen[0]


class CopiesTheCode(PretendModel):
    """Answers with the code that it was sent for the receipt FL-3, as a real model does."""

    def __init__(self, other=False):
        super().__init__(*READS)
        self.other = other

    def chat(self, model, messages, seconds, **options):
        if self.steps:
            return super().chat(model, messages, seconds, **options)
        records = json.loads(messages[1]["content"].split("Records already read: ")[1])
        code = next(r["reference"] for r in records if r["id"] == "FL-3")
        bank = next(r["bank"] for r in records if r["id"] == "FL-3")
        assert code.startswith("REF-") and bank.startswith("Bank ")
        self.code = code = "REF-ZZZ" if self.other else code
        self.steps = [("submit_report", {
            "cause": "Not known yet.", "message": f"Subject: {code}\n\nHello {bank}, please check {code}.",
            "claims": [{"text": f"{code} from {bank} was due at 13:00.", "records": ["FL-3"]}]})]
        return super().chat(model, messages, seconds, **options)


def test_92_the_answer_comes_back_with_real_names_inside_clem(demo):
    demo.go("13:30")
    report = investigate(take_snapshot(demo.case().id), CopiesTheCode())
    assert report.mode == "agent"
    assert report.claims[0]["text"] == "KST-88210 from Kestrel Bank was due at 13:00."
    assert report.draft == "Subject: KST-88210\n\nHello Kestrel Bank, please check KST-88210."


def test_92_an_invented_reference_is_not_shown(demo):
    demo.go("13:30")
    report = investigate(take_snapshot(demo.case().id), CopiesTheCode(other=True))
    assert report.mode == "template"
    assert report.rejected[0]["problem"] == "It names a reference that is not in the record."


# --- test 90: every demo address ---

def _demo_posts() -> list[tuple[str, dict]]:
    paths = [p for p, methods in app.openapi()["paths"].items() if p.startswith("/api/demo") and "post" in methods]
    bodies = {"/api/demo/jump": {"minutes": 15}, "/api/demo/run": {"running": True}, "/api/demo/reset": {}}
    found = []
    for path in paths:
        if "{name}" in path:
            from app.api.v1.simulator.service import SCENARIOS
            found += [(path.replace("{name}", name), {}) for name in SCENARIOS]
        else:
            found.append((path, bodies[path]))  # a new address must be added here
    return found


def _rows() -> tuple:
    with session_scope() as session:
        tables = [r for r in session.scalars(text("SELECT table_name FROM information_schema.tables WHERE "
                                                  "table_schema = 'clem' ORDER BY table_name"))]
        return tuple(session.scalar(text(f'SELECT md5(coalesce(string_agg(t::text, \'|\' ORDER BY t::text), \'\')) '
                                         f'FROM clem."{name}" t')) for name in tables)


def test_90_with_demo_mode_off_nobody_can_use_a_demo_address(demo, client, monkeypatch):  # noqa: F811
    demo.go("13:30")
    addresses = _demo_posts()
    assert len(addresses) == 16
    monkeypatch.setenv("DEMO_MODE", "false")
    get_settings.cache_clear()
    try:
        for who in demo.users:
            sign_in(client, who)
            before = _rows()
            for path, body in addresses:
                assert client.post(path, json=body).status_code == 403, (who, path)
            assert _rows() == before
            view = client.get("/api/demo").json()
            assert (view["buttons"], view["can_reset"]) == ([], False) and view["now"]  # people still see the clock
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_90_with_demo_mode_on_every_demo_address_answers(demo, client):  # noqa: F811
    sign_in(client, "treasurer")
    for path, body in [a for a in _demo_posts() if "/play/" not in a[0] and "run" not in a[0]]:
        assert client.post(path, json=body).is_success, path
    client.cookies.clear()
    for path, body in _demo_posts():
        assert client.post(path, json=body).status_code == 401, path


# --- test 91: the same numbers everywhere ---

def test_91_every_screen_shows_the_same_plan(demo, client):  # noqa: F811
    new_demo_day("two_late")
    demo.go("13:30")
    sign_in(client, "treasurer")
    desk = Desk(demo, client)
    case = desk.cases()[0]
    plan = next(p for p in desk.plan()["payments"] if p["reference"] == "EXT-2001")
    stress = client.get("/api/stress").json()
    line = next(p for p in stress["plans"] if p["account"] == "USD Custody")
    tested = next(p for p in stress["today"]["payments"] if p["reference"] == "EXT-2001")
    position = next(a for a in client.get("/api/position").json()["accounts"] if a["name"] == "USD Custody")
    assert {case["card"]["shortfall"], plan["shortfall"], line["payment"]["shortfall"], tested["short"]} == {2 * M}
    assert {case["card"]["decide_by"], plan["decide_by"], line["payment"]["decide_by"]} == {plan["decide_by"]}
    assert case["figures"] == position["figures"]
    assert (line["usable"], line["committed"]) == (case["figures"]["usable"], case["figures"]["committed"])

    assert desk.propose(case).is_success and desk.answer(case).is_success
    demo.go("14:05")
    sign_in(client, "treasurer")
    case = client.get(f"/api/cases/{case['id']}").json()
    payment = next(p for p in case["payments"] if p["reference"] == "EXT-2001")
    value = next(v for v in client.get("/api/value").json()["cases"] if v["payment"] == "EXT-2001" and v["funded"])
    for name in ("decision", "proposed_by", "approved_by"):
        assert value[name] == payment[name], name
    assert (value["shortfall"], payment["result"]) == (2 * M, "settled")
    book = load_workbook(io.BytesIO(client.get(f"/api/cases/{case['id']}/report").content))
    cells = [[c.value for c in row] for sheet in book for row in sheet]
    paid = next(r for r in cells if r[0] == "EXT-2001")
    assert paid[1:6] == [14 * M, f"{payment['decision']}. Approved.", "Tara Dsouza", "Chirag Patel", "Paid"]
    assert ["Usable cash", case["figures"]["usable"]] in [r[:2] for r in cells]
    checks = {c["key"]: c["state"] for c in client.get("/api/checks").json()["checks"]}
    assert checks["plans"] == checks["balances"] == checks["counted_once"] == checks["two_people"] == "pass"


def test_the_plan_check_finds_a_case_that_shows_another_gap(demo, client):  # noqa: F811
    new_demo_day("two_late")
    demo.go("13:30")
    from app.worker.engine import changing
    with changing() as session:
        columns = ", ".join(c.name for c in DecisionCard.__table__.columns if c.name not in ("id", "version", "result"))
        session.execute(text(f"INSERT INTO clem.decision_card (version, result, {columns}) SELECT version + 1, "
                             f"jsonb_set(result, '{{shortfall}}', '1'), {columns} FROM clem.decision_card "
                             "WHERE id = (SELECT max(id) FROM clem.decision_card)"))
    sign_in(client, "treasurer")
    found = next(c for c in client.get("/api/checks").json()["checks"] if c["key"] == "plans")
    assert found["state"] == "fail" and "shows a gap of $1 for EXT-2001" in found["records"][0]


def test_the_second_demo_day_does_not_change_the_usual_one(demo):
    usual = [e.label for e in demo.rows(SimEvent)]
    new_demo_day("two_late")
    assert demo.rows(AppState, AppState.key == "planner", order=AppState.key)[0].value == {"on": True}
    new_demo_day()
    assert [e.label for e in demo.rows(SimEvent)] == usual
    assert demo.rows(AppState, AppState.key == "planner", order=AppState.key)[0].value == {"on": False}
    assert demo.rows(Event) and demo.rows(Movement) is not None
