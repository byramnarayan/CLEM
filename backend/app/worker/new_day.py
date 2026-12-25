"""The change of the day in a live system. Every account changes by its own calendar. Nothing that is open is lost."""
from datetime import datetime

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.past_flows import save_unplanned
from app.api.v1.facts.services.repeating import payments_for
from app.core.clock import zone
from app.core.settings_store import PLANNER
from app.models import AccountDay, AppState, ExpectedFlow
from app.reference_cache import reference_cache
from app.worker.day import Day


def changes(day: Day, now: datetime) -> bool:
    """Is it another day now, for CLEM or for one of the accounts?"""
    return _date(now) != _date(day.now) or any(
        row.day < business_date(day.reference.accounts[row.account_id], now) for row in day.account_days.values())


def _date(moment: datetime):
    return moment.astimezone(zone()).date()


def turn(day: Day, now: datetime) -> None:
    """Closes the days that ended before `now`, with the figures of the last moment. The caller reads the new day."""
    for row in list(day.account_days.values()):
        account = day.reference.accounts[row.account_id]
        today = business_date(account, now)
        if row.day >= today:
            continue
        row.closing, row.closed_at = day.book(account.id), now
        day.session.flush()
        new = AccountDay(account_id=account.id, day=today, opening=row.closing, state="worked_out")
        if row.state == "differs":  # nobody answered yet, so the same difference goes on
            new.state, new.statement_id = "differs", row.statement_id
            new.bank_figure = row.closing + row.bank_figure - row.opening
        day.session.add(new)
        for flow in day.flows.values():
            due = business_date(account, flow.due_at)
            if flow.account_id == account.id and flow.status in ("open", "doubt") and flow.carried_from is None \
                    and due < today:
                flow.carried_from = due
        day.session.flush()
        day.session.add_all(payments_for(day.session, account, today, lambda: day.ids.next(ExpectedFlow)))
        if save_unplanned(day, account.id, row.day):
            reference_cache.changed(day.session)
    if _date(now) != _date(day.now):  # the rules never change in the middle of a day
        day.session.merge(AppState(key=PLANNER, value={"on": bool(day.setting("account_plan"))}))
    day.session.flush()
