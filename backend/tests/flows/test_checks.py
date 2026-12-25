"""The checks page: a healthy day passes, and each kind of damage is found and named."""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace as Row

import pytest
from sqlalchemy import text

from app.api.v1.checks.services import check_run as service
from app.api.v1.checks.services import record_checks as rules
from app.api.v1.checks.services.check_facts import read_facts
from app.core.database import session_scope


def answers():
    return {c["key"]: c for c in service.run_checks()["checks"]}


def states():
    return {key: c["state"] for key, c in answers().items()}


ALL_PASS = {"balances": "pass", "owners": "pass", "two_people": "pass", "counted_once": "pass", "plans": "pass",
            "feeds": "pass"}


def test_a_healthy_day_passes(demo):
    assert states() == ALL_PASS
    case = demo.play("duplicate_credit").go("14:00").case()
    demo.propose("treasurer", case, "borrow")
    demo.answer("checker", case)
    demo.go("14:35")
    found = answers()
    assert {k: c["state"] for k, c in found.items()} == ALL_PASS
    assert found["two_people"]["looked_at"] == "answered proposals: 1"
    assert all(c["checked_at"] for c in found.values())


def test_a_wrong_balance_is_named(demo):
    with session_scope() as session:
        session.execute(text("UPDATE clem.movement SET amount = amount + 1 WHERE reference = 'ALD-10221'"))
    found = answers()["balances"]
    assert found["state"] == "fail" and found["records"][0].startswith("USD Nostro: CLEM shows")


def test_a_silent_feed_fails_and_its_balance_is_not_checked(demo):
    demo.go("13:30").play("break_feed").go("13:50")
    found = answers()
    assert found["feeds"]["state"] == "fail" and "Meridian" in found["feeds"]["records"][0]
    assert found["balances"]["state"] == "not_checked" and "USD Nostro" in found["balances"]["not_seen"][0]


def test_a_case_without_a_deadline_is_named(demo):
    demo.go("13:30")
    with session_scope() as session:
        session.execute(text('UPDATE clem."case" SET clock_ends_at = NULL'))
    found = answers()["owners"]
    assert found["state"] == "fail" and "Case 1 has no deadline" in found["records"][0]


def test_cash_counted_twice_is_named(demo):
    with session_scope() as session:
        session.execute(text("""INSERT INTO clem.match (expected_id, movement_id, rule, amount, status)
            SELECT expected_id, movement_id, rule, amount, status FROM clem.match
            WHERE status = 'confirmed' LIMIT 1"""))
    found = answers()["counted_once"]
    assert found["state"] == "fail" and found["records"][0].startswith("MV-")


def test_the_same_message_counted_twice_is_named(demo):
    facts = read_facts()
    first = facts.day.movements[0]
    facts.day.movements.append(Row(id=999, event_id=first.event_id, direction="out", status="matched",
                                   amount=Decimal(1), reference="X", account_id=first.account_id))
    assert "was counted 2 times" in rules.counted_once(facts).wrong[0]


def test_one_person_doing_both_is_named(demo):
    """The database refuses this, so the check gets a made-up row."""
    facts, user = read_facts(), demo.users["senior"]
    facts.proposals.append(Row(id=7, case_id=3, proposed_by_id=user.id, decided_by_id=user.id))
    assert "Proposal 7 on case 3" in rules.two_people(facts).wrong[0]


def test_a_check_that_cannot_run_never_passes(demo, monkeypatch):
    broken = rules.Check("x", "x", "x", lambda facts: 1 / 0)
    assert service.run_one(broken, read_facts())["state"] == "not_checked"
    monkeypatch.setattr(service, "read_facts", lambda: 1 / 0)
    assert set(states().values()) == {"not_checked"}


@pytest.mark.parametrize("minutes, state", [(15, []), (16, ["wrong"])])
def test_the_feed_limit_is_exact(demo, minutes, state):
    facts = read_facts()
    feed = next(f for f in facts.day.feeds.values() if f.code == "MERIDIAN")
    feed.last_heartbeat = facts.day.now - timedelta(minutes=minutes)
    assert len(rules.feeds(facts).wrong) == len(state)
