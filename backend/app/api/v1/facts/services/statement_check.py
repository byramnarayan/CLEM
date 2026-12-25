"""
File:    app/api/v1/facts/services/statement_check.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Does the bank's own statement add up? It proves that no entry is missing. CLEM shows a wrong opening balance,
         and never corrects it.
"""
from datetime import date
from decimal import Decimal

from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.roles import need
from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent, StatementPage
from app.core.errors import Conflict, NotFound
from app.core.money import show_money
from app.models import Movement, Statement, User
from app.worker.day import Day

PROVEN, FAILED, NOT_CHECKED = "proven", "failed", "not_checked"


def save_statements(day: Day, events: list[NormalEvent], file_id: int | None) -> list[Statement]:
    """Saves each page of a file, and checks the statements that they belong to. Returns one row for each statement."""
    pages: dict[tuple[str, int], tuple[StatementPage, list[NormalEvent]]] = {}
    for event in events:
        if event.statement:
            pages.setdefault((event.payload["account"], id(event.statement)), (event.statement, []))[1].append(event)
    touched: dict[tuple, Statement] = {}
    for (code, _), (page, lines) in pages.items():
        account = day.reference.account_by_code.get(code)
        if account is None:
            raise BadMessage(f"Unknown account: {code}")
        row = Statement(
            account_id=account.id, file_id=file_id, number=page.number, page=page.page, last_page=page.last_page,
            intraday=page.intraday, opens_day=page.opens_day, opening=page.opening, closing=page.closing,
            entries_total=page.total, business_date=page.business_date or business_date(account, day.now),
            state=NOT_CHECKED, reason="")
        day.session.add(row)
        day.session.flush()  # its number is needed for the entries
        day.statements.append(row)
        _link(day, row, lines)
        group = statement_pages(day, row)
        state, reason = _check(day, group)
        for one in group:
            one.state, one.reason = state, reason
        touched[(row.account_id, row.number, row.business_date)] = row
    return list(touched.values())


def _link(day: Day, row: Statement, lines: list[NormalEvent]) -> None:
    mine = {(e.source, e.message_id) for e in lines}
    ids = {r.id for r in day.entries.rows if (r.source, r.message) in mine}
    movements: list[Movement] = [*day.movements, *(h.movement for h in day.held.values())]
    for movement in movements:
        if movement.id in ids and movement.statement_id is None:
            movement.statement_id = row.id


def statement_pages(day: Day, row: Statement) -> list[Statement]:
    """The pages of one statement in order. When a page came twice, the newest one is used."""
    same = {s.page: s for s in day.statements
            if (s.account_id, s.number, s.business_date) == (row.account_id, row.number, row.business_date)}
    return [same[page] for page in sorted(same)]


def _check(day: Day, pages: list[Statement]) -> tuple[str, str]:
    first, last = pages[0], pages[-1]
    account = day.reference.accounts[first.account_id]

    def money(amount: Decimal) -> str:
        return show_money(amount, account.currency)
    if [p.page for p in pages] != list(range(1, len(pages) + 1)) or not last.last_page:
        return NOT_CHECKED, "A page is missing."
    if first.opening is None or last.closing is None:
        return NOT_CHECKED, "The file does not have both balances."
    total = first.opening + sum((p.entries_total for p in pages), Decimal(0))
    if total != last.closing:
        if last.intraday:
            return NOT_CHECKED, "A report during the day may hold only a part of the entries."
        return FAILED, f"The opening balance and the entries give {money(total)}, but the bank closes with " \
                       f"{money(last.closing)}."
    before = _closing_before(day, first)
    if first.opens_day and before is not None and before != first.opening:
        return FAILED, f"It opens with {money(first.opening)}, but the statement before it closed with {money(before)}."
    if day.live:
        return PROVEN, "All checks agree."  # openings.py compares it with the balance that CLEM worked out
    ours: date = account.opening_balance_date or business_date(account, day.now)
    if first.opens_day and first.business_date == ours and first.opening != account.opening_balance:
        return FAILED, f"The bank opens with {money(first.opening)}, but CLEM uses {money(account.opening_balance)}."
    return PROVEN, "All checks agree."


def _closing_before(day: Day, first: Statement) -> Decimal | None:
    earlier = [s for s in day.statements if s.account_id == first.account_id and s.business_date < first.business_date
               and s.last_page and not s.intraday and s.closing is not None]
    return max(earlier, key=lambda s: (s.business_date, s.id)).closing if earlier else None


def statement_row(day: Day, row: Statement) -> dict:
    pages, account = statement_pages(day, row), day.reference.accounts[row.account_id]
    first, last = pages[0], pages[-1]
    total = sum((p.entries_total for p in pages), Decimal(0))
    known = first.opening is not None and last.closing is not None and row.state != NOT_CHECKED
    return {
        "id": max(p.id for p in pages), "account": account.name, "currency": account.currency, "number": row.number,
        "pages": len(pages), "business_date": row.business_date, "state": row.state, "reason": row.reason,
        "opening": None if first.opening is None else float(first.opening), "entries_total": float(total),
        "closing": None if last.closing is None else float(last.closing),
        "difference": float(last.closing - first.opening - total) if known else None,
        "answered_by": row.answered_by, "answered_at": row.answered_at, "answer_reason": row.answer_reason}


def list_statements(day: Day) -> list[dict]:
    """The newest first, one row for each statement."""
    rows, seen = [], set()
    for row in reversed(day.statements):
        key = (row.account_id, row.number, row.business_date)
        if key not in seen:
            seen.add(key)
            rows.append(statement_row(day, row))
    return rows


def answer_statement(day: Day, user: User, statement_id: int, reason: str) -> None:
    """The senior asked the bank. The result stays "failed", with the answer beside it, and the advice is free again."""
    need(user, "check_statement")
    row = next((s for s in day.statements if s.id == statement_id), None)
    if row is None:
        raise NotFound("This statement")
    if row.state != FAILED or row.answered_by:
        raise Conflict("This statement does not wait for an answer.", "answered")
    reason = need_reason(reason)
    for page in statement_pages(day, row):
        page.answered_by, page.answered_at, page.answer_reason = user.name, day.now, reason
