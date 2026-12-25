"""What a live system reads besides today: the days of every account, and everything of earlier days that is still open.

In the demo none of this exists. There the day starts empty.
"""
from collections.abc import Callable
from datetime import date, datetime, timedelta

from sqlalchemy import Select, and_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api.v1.cases.services.lifecycle import CLOSED
from app.models import AccountDay, Case, CasePayment, Event, ExpectedFlow, Match, Movement, PaymentInstruction

# Money that came in and is not explained yet. It stays with the account until somebody explains it.
UNRESOLVED = ("unexpected", "suggested", "duplicate")
TWO_DAYS = timedelta(days=2)  # an account in another time zone can be on another date than CLEM


def _watched(cases: set[int]) -> Select:
    """The open cases, and the closed ones that a person looks at now."""
    return select(Case).where(or_(Case.step != CLOSED, Case.id.in_(cases)))


def flows_of(start: datetime, cases: set[int]) -> Select:
    watched = _watched(cases).subquery()
    funding = select(watched.c.id).where(
        ExpectedFlow.reference.like(literal("CLEM-") + func.cast(watched.c.id, ExpectedFlow.reference.type)
                                    + "-FUND-%")).correlate(ExpectedFlow).exists()
    return select(ExpectedFlow).where(or_(
        and_(ExpectedFlow.due_at >= start, ExpectedFlow.due_at < start + TWO_DAYS),
        and_(ExpectedFlow.status.in_(("open", "doubt")), ExpectedFlow.due_at < start + TWO_DAYS),
        ExpectedFlow.settled_at >= start,
        ExpectedFlow.id.in_(select(watched.c.expected_id).where(watched.c.expected_id.is_not(None))),
        ExpectedFlow.id.in_(select(CasePayment.payment_id).where(CasePayment.case_id.in_(select(watched.c.id)))),
        funding)).order_by(ExpectedFlow.due_at, ExpectedFlow.id)


def movements_of(start: date, cases: set[int]) -> Select:
    """Today's entries, and the earlier ones that somebody still works on. What the earlier ones add is already in the
    opening balance, see Day.balance."""
    watched = _watched(cases).subquery()
    matched = select(Match.movement_id).where(Match.status.in_(("confirmed", "suggested")), or_(
        Match.expected_id.in_(select(watched.c.expected_id).where(watched.c.expected_id.is_not(None))),
        Match.expected_id.in_(select(CasePayment.payment_id).where(CasePayment.case_id.in_(select(watched.c.id))))))
    open_money = and_(Movement.direction == "in", or_(Movement.status.in_(UNRESOLVED), Movement.excess_amount > 0))
    unresolved = select(Movement.id).where(open_money)
    return select(Movement).where(Movement.counted_on.is_not(None), or_(
        Movement.counted_on >= start, open_money, Movement.reverses_id.in_(unresolved), Movement.id.in_(matched),
        Movement.id.in_(select(watched.c.movement_id).where(watched.c.movement_id.is_not(None)))))


def instructions_of(start: datetime, cases: set[int]) -> Select:
    watched = _watched(cases).subquery()
    return select(PaymentInstruction).where(or_(
        PaymentInstruction.release_at >= start,
        PaymentInstruction.id.in_(select(watched.c.instruction_id).where(watched.c.instruction_id.is_not(None))))
    ).order_by(PaymentInstruction.id)


def open_days() -> Callable[[Session], dict[int, AccountDay]]:
    """The open day of every account."""
    return lambda session: {d.account_id: d for d in session.scalars(
        select(AccountDay).where(AccountDay.closing.is_(None)))}


def first_days(session: Session) -> dict[int, date]:
    """From this day on CLEM worked out the balances itself. A figure of the bank that a person took starts it again."""
    rows = select(AccountDay).ext(distinct_on(AccountDay.account_id)).where(
        or_(AccountDay.state == "given", AccountDay.correction != 0)).order_by(
        AccountDay.account_id, AccountDay.day.desc())
    return {d.account_id: d.day for d in session.scalars(rows)}


def last_files(session: Session) -> dict[int, datetime]:
    """When the last file with entries of each account came."""
    return dict(session.execute(select(Movement.account_id, func.max(Event.learned_at)).join(
        Event, Event.id == Movement.event_id).group_by(Movement.account_id)).all())
