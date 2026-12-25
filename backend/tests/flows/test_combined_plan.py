"""The combined plan on the demo day: propose once, approve once, and follow every part."""
import pytest
from sqlalchemy import text

from app.api.v1.decision.services.advice_rules import decide
from app.api.v1.simulator.services.demo_buttons import _add_cash
from app.api.v1.value.services.value_report import value_today
from app.core.database import session_scope
from app.core.errors import ClemError, Conflict, NotAllowed
from app.models import CaseEvent, DecisionCard, ExpectedFlow, Proposal, SimEvent
from app.worker.engine import change_bank_plan, change_now, changing


def option(card, name):
    return next(o for o in card.result["options"] if o["id"] == name)


def funding(demo):
    return {f.reference: f for f in demo.rows(ExpectedFlow, ExpectedFlow.kind == "funding")}


def bank_forgets(*names):
    """The bank never sends these movements."""
    with changing() as session:
        for event in session.query(SimEvent).filter(SimEvent.label.in_(names)):
            session.delete(event)


def test_one_source_is_enough_so_nothing_changes(demo):
    card = demo.go("14:00").card()
    assert card.option == "borrow" and [o["id"] for o in card.result["options"]] == ["borrow", "own_cash", "wait"]


def test_the_plan_is_approved_once_and_every_part_arrives(demo):
    case = demo.play("low_borrowing").go("14:00").case()
    card = demo.card(case)
    plan = option(card, "plan")
    assert card.option == "plan" and card.advice == "act" and card.headline == plan["label"]
    assert sum(p["amount"] for p in plan["parts"]) == pytest.approx(3_000_000)
    assert {p["kind"] for p in plan["parts"]} == {"own_cash", "borrow"}
    assert option(card, "borrow")["why_not"] == "Only $2M can be borrowed today"
    demo.propose("treasurer", case, "plan")
    demo.answer("checker", case)
    assert demo.moves(case).count("approved") == 1
    parts = demo.rows(Proposal)[0].parts
    assert all(p["reference"] in funding(demo) for p in parts)
    demo.go("14:35")
    assert demo.flow("CLR-4471").status == "settled" and demo.case().step == "accepting"
    assert float(demo.outcome(case).actual_cost) == pytest.approx(plan["cost_if_needed"])
    total = value_today()["totals"][0]
    assert total["fix_cost"]["amount"] == pytest.approx(plan["cost_if_needed"])
    assert total["cost_avoided"]["amount"] == pytest.approx(card.result["cost_of_failing"] - plan["cost_if_needed"])


def test_sources_keep_their_buffer_and_their_own_payments(demo):
    demo.play("low_borrowing").go("14:00")
    sources = {s["account"]: s["amount"] for s in demo.card().inputs["sources"]}
    assert sources["USD Custody"] == 700_000  # 12.0 less 7.8 and 3.0 for its payments, less 0.5 it keeps
    assert 0 < sources["USD Operations"] < 1_600_000


def test_a_flexible_payment_is_delayed_and_still_paid_today(demo):
    demo.play("low_borrowing").play("flexible_payment").go("14:00")
    case, card = demo.case(), demo.card()
    assert card.result["shortfall"] == 3_400_000
    delay = next(p for p in option(card, "plan")["parts"] if p["kind"] == "delay")
    assert (delay["amount"], delay["cost"], delay["reference"]) == (400_000, 50, "SUP-7720")
    demo.propose("treasurer", case, "plan")
    demo.answer("checker", case)
    assert demo.flow("SUP-7720").due_at > demo.at("14:30") and "delayed" in demo.moves(case)
    demo.go("14:35")
    assert demo.flow("CLR-4471").status == "settled" and demo.flow("SUP-7720").status == "open"
    demo.go("17:10")
    assert {demo.flow(r).status for r in ("SUP-7720", "SUP-7715", "MRG-9011", "OAK-5120", "INT-2207")} == {"settled"}


def test_a_fixed_deadline_is_never_delayed(demo):
    demo.play("low_borrowing").play("flexible_payment")
    with changing() as session:
        session.query(ExpectedFlow).filter(ExpectedFlow.reference == "SUP-7720").one().hard_deadline = True
    demo.go("14:00")
    assert demo.card().inputs["delays"] == []


def test_two_people_and_the_limit_on_the_total(demo):
    from app.models import Setting
    demo.play("low_borrowing").go("14:00")
    case = demo.case()
    demo.propose("senior", case, "plan")
    with pytest.raises(NotAllowed, match="another person"):
        demo.answer("senior", case)
    with changing() as session:  # each part is below this limit, the whole plan is not
        session.add(Setting(key="approval_limit", version=2, value=2_500_000, set_by="a", approved_by="b",
                            valid_from=demo.at("08:00")))
    with pytest.raises(NotAllowed, match="senior"):
        demo.answer("checker", case)


def test_one_late_part_sends_the_case_back_with_the_rest(demo):
    case = demo.play("low_borrowing").go("13:40").case()
    demo.propose("treasurer", case, "plan", reason="Early is safer")
    demo.answer("checker", case)
    parts = demo.rows(Proposal)[0].parts
    lost = parts[0]
    bank_forgets(lost["reference"], lost["reference"] + "-OUT")
    demo.go("14:05")
    case, card = demo.case(), demo.card()
    assert case.step == "resolving" and demo.rows(Proposal)[0].status == "approved"
    with session_scope() as session:  # the approval stays as it was. Its result is saved beside it
        assert session.scalars(text("SELECT result FROM clem.proposal_result")).all() == ["failed"]
    assert card.result["shortfall"] == pytest.approx(lost["amount"])
    states = {r: f.status for r, f in funding(demo).items() if not r.endswith("-OUT")}
    assert states.pop(lost["reference"]) == "failed" and set(states.values()) == {"settled"}
    demo.propose("treasurer", case, card.option, version=card.version)
    demo.answer("checker", case)
    demo.go("14:40")
    done = sum(p["cost"] for p in parts[1:])
    assert demo.flow("CLR-4471").status == "settled"
    second = option(card, card.option)["cost_if_needed"]
    assert float(demo.outcome(case).actual_cost) == pytest.approx(done + second, abs=0.02)
    assert value_today()["totals"][0]["fix_cost"]["amount"] == pytest.approx(done + second, abs=0.02)


def test_a_changed_balance_needs_a_fresh_plan(demo):
    case = demo.play("low_borrowing").go("14:00").case()
    demo.propose("treasurer", case, "plan")
    before = demo.card(case)
    # $100,000 leaves Operations without a plan, so that account can give less now
    change_bank_plan(lambda session, now: _add_cash(
        session, now, "small", account="OPS-USD-1", direction="out", amount="100000", reference="X-1", party="",
        unscheduled=True))
    after = demo.card(case)
    assert after.amount == before.amount and option(after, "plan")["parts"] != option(before, "plan")["parts"]
    assert demo.rows(Proposal)[0].status == "stale"
    with pytest.raises(Conflict, match="can no longer be approved"):
        demo.answer("checker", case)


def test_not_enough_goes_to_the_senior_and_is_never_a_solution(demo):
    from app.models import AppState
    with changing() as session:
        session.add(AppState(key="borrow_today", value={"limit": "500000"}))
    case = demo.go("14:00").case()
    card = demo.card(case)
    assert card.advice == "no_advice" and card.option is None and card.result["missing"] > 0
    assert "is still missing" in card.result["notes"][0]
    assert [o["id"] for o in card.result["options"] if o["available"]] == ["wait"]
    assert case.owner_id == demo.users["senior"].id and case.escalated
    assert any("sources together" in e.text for e in demo.rows(CaseEvent, CaseEvent.case_id == case.id))
    with pytest.raises(ClemError, match="does not have that option"):
        demo.propose("treasurer", case, "plan")


def test_plan_cards_and_old_cards_can_be_rebuilt(demo):
    demo.play("low_borrowing").play("flexible_payment").go("14:20")
    for card in demo.rows(DecisionCard):
        assert decide(card.inputs) == card.result
        old = {k: v for k, v in card.inputs.items() if k not in ("sources", "delays", "later")}
        assert all(o["id"] != "plan" for o in decide(old)["options"])


def test_a_new_day_forgets_the_low_limit(demo):
    from app.setup import new_demo_day
    demo.play("low_borrowing")
    new_demo_day()
    assert demo.go("14:00").card().option == "borrow"


def test_cash_can_move_from_the_source_only_once(demo):
    """The source account counts the approved transfer at once, so it is not offered twice."""
    case = demo.play("low_borrowing").go("14:00").case()
    demo.propose("treasurer", case, "plan")
    demo.answer("checker", case)
    from app.api.v1.decision.services.plan_facts import spare_accounts
    left = change_now(lambda p: spare_accounts(p.day, case.account_id))
    used = {p.get("account") for p in demo.rows(Proposal)[0].parts}
    assert all(s["account"] not in used or s["amount"] < 100_000 for s in left)
