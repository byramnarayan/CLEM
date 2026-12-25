"""
File:    app/api/v1/facts/services/openings.py
Feature: Read bank data and match feeds (1, 2)
Purpose: In a live system CLEM works out every opening balance itself. The bank has the last word: its statement
         confirms the balance, or it differs, and then the senior decides. CLEM never corrects a balance by itself.
"""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.api.v1.cases.services.common import find_open_case, need_reason
from app.api.v1.cases.services.history import SYSTEM, move_case, record
from app.api.v1.cases.services.lifecycle import CLOSED
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.held_entries import HELD, NOT_COUNTED, REPLACED
from app.api.v1.facts.services.past_flows import save_unplanned
from app.core.errors import ClemError, Conflict
from app.core.money import show_money
from app.models import AccountDay, Case, Movement, User
from app.worker.day import Day, signed

LOOK_BACK = timedelta(days=10)  # a statement can come some days late
WAITS = ("given", "worked_out", "differs")
BANK, CLEM = "bank", "clem"


def open_question(day: Day, account_id: int) -> Case | None:
    """The question stays open over the end of the day, so there is one case for each account."""
    return next((c for c in day.open_cases() if c.type == "opening_differs" and c.account_id == account_id), None)


def compare_openings(pipeline) -> None:
    """Every opening balance that no statement confirmed yet, also of a day that is closed by now."""
    day = pipeline.day
    if not day.live or not day.statements:
        return
    with day.session.no_autoflush:
        rows = list(day.session.scalars(select(AccountDay).where(
            AccountDay.state.in_(WAITS), AccountDay.day >= day.now.date() - LOOK_BACK).order_by(AccountDay.day)))
    for row in rows:
        before = day.session.scalar(select(AccountDay.day).where(
            AccountDay.account_id == row.account_id, AccountDay.day < row.day).order_by(AccountDay.day.desc()).limit(1))
        found = _bank_opening(day, row, before)
        if found is None:
            continue
        figure, statement_id = found
        ours = row.opening + _came_later(day, row, before)
        new_figure = figure - ours + row.opening
        if figure == ours:
            _agreed(day, row, figure, statement_id)
            if before and save_unplanned(day, row.account_id, before):
                pipeline.history_changed = True
        elif row.state != "differs" or row.bank_figure != new_figure:
            row.state, row.statement_id, row.bank_figure = "differs", statement_id, new_figure
            if row.closing is None:
                _ask_senior(pipeline, row, figure - ours)


def _agreed(day: Day, row: AccountDay, figure: Decimal, statement_id: int) -> None:
    row.state, row.bank_figure, row.statement_id = "confirmed", figure, statement_id
    today = day.account_days.get(row.account_id)
    if today and today is not row and today.state == "differs" and today.statement_id == statement_id:
        today.state, today.bank_figure, today.statement_id = "worked_out", None, None  # it was the same difference
    case = open_question(day, row.account_id)
    if case and (today is None or today.state != "differs"):
        move_case(day.session, case, CLOSED, SYSTEM, day.now,
                  "The missing entry came. Now the bank and CLEM have the same opening balance.")


def _bank_opening(day: Day, row: AccountDay, before) -> tuple[Decimal, int] | None:
    """The closing balance of the day before, or the opening balance of this day. The statement must be complete."""
    good = [s for s in day.statements if s.account_id == row.account_id and not s.intraday
            and (s.state == "proven" or s.state == "failed" and s.answered_by)]
    for s in reversed(good):
        if before and s.business_date == before and s.last_page and s.closing is not None:
            return s.closing, s.id
        if s.business_date == row.day and s.opens_day and s.page == 1 and s.opening is not None:
            return s.opening, s.id
    return None


def _came_later(day: Day, row: AccountDay, before) -> Decimal:
    """Entries of earlier days that were not in our closing balance: they counted later, or still wait for a person."""
    if before is None:
        return Decimal(0)
    rows = day.session.scalars(select(Movement).where(
        Movement.account_id == row.account_id, Movement.booking_date < row.day, Movement.booking_date.is_not(None),
        Movement.status.not_in((REPLACED, NOT_COUNTED)), Movement.bank_status.is_distinct_from("PDNG"),
        Movement.bank_status.is_distinct_from("INFO")))
    first = day.first_days.get(row.account_id)
    return sum((signed(m) for m in rows if (m.counted_on >= row.day if m.counted_on else m.status == HELD)
                and first is not None and m.booking_date >= first), Decimal(0))


def _ask_senior(pipeline, row: AccountDay, difference: Decimal) -> None:
    account = pipeline.day.reference.accounts[row.account_id]

    def money(amount: Decimal) -> str:
        return show_money(amount, account.currency)
    text = f"For {row.day} the bank says {money(row.bank_figure)}, and CLEM worked out {money(row.opening)}. " \
           f"The difference is {money(difference)}. CLEM did not change anything."
    evidence, asked = [f"ST-{row.statement_id}"], open_question(pipeline.day, row.account_id)
    if asked:
        record(pipeline.session, asked, "corrected", SYSTEM, pipeline.day.now, text, evidence)
        return
    pipeline.open_case(f"opening:{row.account_id}:{row.day}:{row.statement_id}", "opening_differs",
                       f"{account.name}: the bank opens with another balance", pipeline.day.now, text, evidence,
                       account_id=row.account_id)


def answer_opening(pipeline, user: User, case_id: int, answer: str, reason: str) -> None:
    """The senior asked the bank. The difference goes into the opening balance of today, or our figure stays."""
    need(user, "check_statement")
    day = pipeline.day
    case, row = find_open_case(day, case_id), None
    if case.type == "opening_differs":
        row = day.account_days.get(case.account_id)
    if row is None or row.state != "differs":
        raise Conflict("This opening balance does not wait for an answer.", "answered")
    if answer not in (BANK, CLEM):
        raise ClemError("Please pick an answer from the list.", "bad_answer")
    reason = need_reason(reason)
    row.answered_by, row.answered_at, row.answer_reason = user.name, day.now, reason
    currency = day.reference.accounts[row.account_id].currency
    if answer == BANK:
        row.correction += row.bank_figure - row.opening
        row.opening, row.state = row.bank_figure, "corrected"
        day.first_days[row.account_id] = row.day
        said = f"The opening balance is now {show_money(row.opening, currency)}, the figure of the bank."
    else:
        row.state, said = "kept", f"The opening balance stays {show_money(row.opening, currency)}."
    move_case(day.session, case, CLOSED, user.name, day.now, f"{said} {reason}", [f"ST-{row.statement_id}"])


def opening_question(day: Day, case: Case) -> dict | None:
    """The two figures, for the screen of the case."""
    row = day.account_days.get(case.account_id) if case.type == "opening_differs" and case.step != CLOSED else None
    if row is None or row.state != "differs":
        return None
    return {"day": row.day, "clem": float(row.opening), "bank": float(row.bank_figure),
            "difference": float(row.bank_figure - row.opening)}
