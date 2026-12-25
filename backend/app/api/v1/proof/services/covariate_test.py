"""
File:    app/api/v1/proof/services/covariate_test.py
Feature: Proof (9)
Purpose: Tests for one account if more knowledge about the day helps the forecast. The model owner asks to turn it on, a
         senior agrees. It can always be turned off by one person.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.roles import may, need
from app.api.v1.estimates.services.chronos_forecast import chronos
from app.api.v1.estimates.services.covariates import SPECIAL
from app.api.v1.proof.services.covariate_score import FIRST_TEST, MOST_NEEDED, lacks, score
from app.core.clock import local_today, real_now
from app.core.database import session_scope
from app.core.errors import ClemError, Conflict, NotAllowed, NotFound
from app.models import CovariateTest, PayDays, User
from app.reference_cache import REAL, Reference, reference_cache
from app.worker.engine import changing

NONE, ASKED, ON, REJECTED, OFF = "none", "asked", "on", "rejected", "off"
AGAIN = timedelta(days=30)
BY_ITSELF = "CLEM, every month"


def open_test(account_id: int, by: str) -> int:
    if not chronos.ready:
        raise ClemError(f"Chronos is not ready. {chronos.problem or 'It is still loading'}.", "no_chronos")
    with changing() as session:
        reference = reference_cache.get(session)
        if account_id not in reference.accounts:
            raise NotFound("This account")
        found = real_days(reference, account_id)
        if found <= FIRST_TEST:
            raise ClemError(f"The test needs more than {FIRST_TEST} real past days of this account, and there are "
                            f"{found}. Made-up days do not count.", "too_few_days")
        test = CovariateTest(account_id=account_id, status="running", started_at=real_now(), run_by=by, result={})
        session.add(test)
        session.flush()
        return test.id


def run_test(test_id: int) -> None:
    with session_scope() as session:
        account_id = session.get(CovariateTest, test_id).account_id
        reference = reference_cache.get(session)
    account = reference.accounts[account_id]
    result = score(chronos, reference.dates[account_id], reference.unscheduled[account_id], account.calendar,
                   reference.knowledge)
    missing = lacks(result)
    with changing() as session:
        test = session.get(CovariateTest, test_id)
        test.status, test.passed = "finished", not missing
        test.result = result | {"lacks": missing, "model": chronos.name}


def test_failed(test_id: int, note: str) -> None:
    with changing() as session:
        test = session.get(CovariateTest, test_id)
        test.status, test.result = "failed", {"note": note}


def due_again(session: Session) -> int | None:
    """An account that uses it, and whose last test is older than a month."""
    for account_id in sorted(reference_cache.get(session).with_covariates):
        last = _newest(session, account_id)
        if last and last.started_at < real_now() - AGAIN:
            return account_id
    return None


def real_days(reference: Reference, account_id: int) -> int:
    return len(reference.unscheduled.get(account_id, [])) if reference.days_from(account_id) == REAL else 0


def _newest(session: Session, account_id: int, *where) -> CovariateTest | None:
    return session.scalar(select(CovariateTest).where(CovariateTest.account_id == account_id, *where)
                          .order_by(CovariateTest.id.desc()).limit(1))


def _decided(session: Session, account_id: int) -> CovariateTest | None:
    """The row that says if the account uses it now."""
    return _newest(session, account_id, CovariateTest.decision.in_((ON, OFF)))


def ask(session: Session, user: User, account_id: int, turn_on: bool, reason: str) -> None:
    need(user, "manage_learning")
    if not turn_on:  # the careful side needs no second person
        row = _decided(session, account_id)
        if row is None or row.decision != ON:
            raise Conflict("It is off already.", "answered")
        row.decision, row.answered_at, row.reason = OFF, real_now(), need_reason(reason)
        row.answered_by_id = user.id
        reference_cache.changed(session)
        return
    row = _newest(session, account_id)
    if row is None or row.status != "finished" or not row.passed:
        raise Conflict("The newest test of this account must pass first.", "not_passed")
    if row.decision != NONE:
        raise Conflict("Someone already asked for this.", "answered")
    row.decision, row.asked_by_id, row.reason = ASKED, user.id, reason.strip() or None


def answer(session: Session, user: User, account_id: int, approve: bool, reason: str) -> None:
    need(user, "approve_covariates")
    row = _newest(session, account_id, CovariateTest.decision == ASKED)
    if row is None:
        raise Conflict("Someone already answered this.", "answered")
    if row.asked_by_id == user.id:
        raise NotAllowed("You asked for this, so another person must approve it.")
    row.decision, row.reason = ON if approve else REJECTED, reason.strip() or None if approve else need_reason(reason)
    row.answered_by_id, row.answered_at = user.id, real_now()
    reference_cache.changed(session)


def save_pay_days(session: Session, user: User, days: list[int]) -> None:
    need(user, "load_holidays")
    session.add(PayDays(days=sorted(set(days)), known_on=local_today(), set_by_id=user.id))
    session.flush()
    reference_cache.changed(session)


def covariate_view(session: Session, user: User) -> dict:
    reference = reference_cache.get(session)
    newest = {}
    for test in session.scalars(select(CovariateTest).order_by(CovariateTest.id)):
        newest[test.account_id] = test
    asked = {t.account_id: t for t in session.scalars(select(CovariateTest).where(CovariateTest.decision == ASKED))}
    names = {u.id: u.name for u in reference.users.values()}

    def shown(test: CovariateTest | None) -> dict | None:
        return test and {"status": test.status, "at": test.started_at, "by": test.run_by, "passed": test.passed,
                         **test.result}
    return {
        "chronos": chronos.name if chronos.ready else None, "problem": chronos.problem,
        "knows": ["weekday", *SPECIAL.values()], "needs": MOST_NEEDED,
        "pay_days": list(reference.knowledge.pay_days[-1][1]) if reference.knowledge.pay_days else [],
        "may_test": may(user, "manage_learning"), "may_set_days": may(user, "load_holidays"),
        "accounts": [{
            "id": a.id, "name": a.name, "real_days": real_days(reference, a.id),
            "on": a.id in reference.with_covariates, "test": shown(newest.get(a.id)),
            "asked_by": names.get(asked[a.id].asked_by_id) if a.id in asked else None,
            "may_ask": may(user, "manage_learning") and a.id in newest and newest[a.id].passed
                       and newest[a.id].decision == NONE and a.id not in reference.with_covariates,
            "may_answer": a.id in asked and may(user, "approve_covariates") and asked[a.id].asked_by_id != user.id,
            # The monthly test failed. The model owner should turn it off.
            "warning": a.id in reference.with_covariates and a.id in newest and newest[a.id].status != "running"
                       and not newest[a.id].passed,
        } for a in reference.accounts.values()]}
