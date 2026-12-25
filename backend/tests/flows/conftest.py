import pytest
from sqlalchemy import select, text

from app.api.v1.cases.services import approval as decide
from app.api.v1.cases.services import review
from app.api.v1.simulator.services.demo_buttons import play
from app.api.v1.simulator.services.seed import DAY_TABLES, add_new_people, seed_reference
from app.core.clock import at_local, zone
from app.core.database import session_scope
from app.models import AppState, Case, CaseEvent, DecisionCard, ExpectedFlow, Outcome, Proposal, User
from app.reference_cache import reference_cache
from app.setup import new_demo_day, upgrade_tables
from app.worker.engine import change_bank_plan, change_now, changing, move_clock, read_clock


class DemoDay:
    """Short helpers, so each test reads like the story it checks."""

    def __init__(self) -> None:
        with session_scope() as session:
            self.users = {u.username: u for u in session.scalars(select(User))}

    def at(self, clock: str):
        with session_scope() as session:
            day = read_clock(session)["now"].astimezone(zone()).date()
        return at_local(day, clock)

    def go(self, clock: str) -> "DemoDay":
        move_clock(self.at(clock))
        return self

    def play(self, name: str) -> "DemoDay":
        change_bank_plan(lambda session, now: play(session, name, now))
        return self

    def rows(self, table, *where, order=None) -> list:
        with session_scope() as session:
            return list(session.scalars(select(table).where(*where).order_by(
                table.id if order is None else order)))

    def cases(self, kind: str) -> list[Case]:
        return self.rows(Case, Case.type == kind)

    def case(self, kind: str = "late_receipt") -> Case:
        found = self.cases(kind)
        assert len(found) == 1, [c.title for c in found]
        return found[0]

    def card(self, case: Case | None = None) -> DecisionCard:
        case = case or self.case()
        return self.rows(DecisionCard, DecisionCard.case_id == case.id)[-1]

    def moves(self, case: Case) -> list[str]:
        return [e.move for e in self.rows(CaseEvent, CaseEvent.case_id == case.id)]

    def flow(self, reference: str) -> ExpectedFlow:
        return self.rows(ExpectedFlow, ExpectedFlow.reference == reference)[0]

    def outcome(self, case: Case) -> Outcome:
        return self.rows(Outcome, Outcome.case_id == case.id)[0]

    def propose(self, who: str, case: Case, option: str, reason: str = "", version: int | None = None) -> int:
        version = version or self.card(case).version
        return change_now(lambda p: decide.propose(
            p.day, self.users[who], case.id, version, option, reason) and p.session.flush()
            or p.day.pending_proposal(case).id)

    def answer(self, who: str, case: Case, approve: bool = True, reason: str = "") -> None:
        waiting = self.rows(Proposal, Proposal.case_id == case.id)[-1]
        change_now(lambda p: decide.answer(p.day, self.users[who], case.id, waiting.id, approve, reason,
                                          self.card(case).version))

    def accept(self, who: str, case: Case) -> None:
        change_now(lambda p: review.accept(p, self.users[who], case.id, ""))

    def dismiss(self, who: str, case: Case, code: str = "false_alarm") -> None:
        change_now(lambda p: review.dismiss(p, self.users[who], case.id, code, "checked by phone"))


@pytest.fixture(scope="session")
def database():
    with session_scope() as session:
        session.execute(text("DROP SCHEMA IF EXISTS clem CASCADE"))
    upgrade_tables()
    with changing() as session:
        seed_reference(session)


def forget_own_data(session) -> None:
    """Accounts, banks and history of an earlier test. A new demo day keeps them, so a test must remove them."""
    if not session.scalar(text("SELECT EXISTS (SELECT FROM clem.source_file WHERE kept) OR "
                               "EXISTS (SELECT FROM clem.reference_change)")):
        return
    tables = ", ".join(f'clem."{name}"' for name in (*DAY_TABLES, "reference_change", "quarantine_row",
                                                     "counterparty_alias"))
    clock = session.scalar(text("SELECT value FROM clem.app_state WHERE key = 'clock'"))
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
    session.add(AppState(key="clock", value=clock))
    session.execute(text("DELETE FROM clem.receipt_history WHERE source <> 'synthetic'"))
    session.execute(text("DELETE FROM clem.unscheduled_day WHERE source = 'loaded'"))
    session.execute(text("DELETE FROM clem.account WHERE source = 'loaded'"))
    session.execute(text("DELETE FROM clem.counterparty WHERE source = 'loaded'"))
    session.execute(text("DELETE FROM clem.feed WHERE by_file"))
    reference_cache.changed(session)


@pytest.fixture
def demo(database) -> DemoDay:
    with changing() as session:
        session.execute(text("TRUNCATE clem.feedback, clem.feedback_result, clem.model_version, "
                             "clem.limit_suggestion, clem.setting_change RESTART IDENTITY CASCADE"))
        session.execute(text("DELETE FROM clem.setting WHERE version > 1"))
        forget_own_data(session)
        add_new_people(session)  # a test that undid a migration removed the Admin, and the setup brings them back
        reference_cache.changed(session)
    new_demo_day()
    return DemoDay()
