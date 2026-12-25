"""The bank's costs, limits and times. Each change adds a version and needs two people."""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import Setting


@dataclass(frozen=True)
class SettingInfo:
    key: str
    label: str
    unit: str
    default: Decimal
    low: Decimal
    high: Decimal
    help: str


def _info(key, label, unit, default, low, high, help_text) -> SettingInfo:
    return SettingInfo(key, label, unit, Decimal(default), Decimal(low), Decimal(high), help_text)


CATALOGUE: dict[str, SettingInfo] = {
    s.key: s
    for s in (
        _info("overnight_rate", "Overnight borrowing rate", "% a year", "5.3", "0", "30",
              "Used to price borrowing."),
        _info("late_fixed_cost", "Cost of missing a fixed deadline", "money", "25000", "0", "10000000",
              "Penalty and repair cost when a payment with a fixed deadline fails."),
        _info("late_interest_rate", "Late interest on the missing amount", "% a year", "10", "0", "50",
              "Added to the cost of missing a deadline."),
        _info("transfer_fee", "Fee to move our own cash", "money", "120", "0", "100000",
              "Used when another of our accounts has enough spare cash."),
        _info("hold_cost", "Cost of a short hold", "money", "250", "0", "1000000",
              "Cost of holding a payment while someone checks the amount."),
        _info("borrow_limit", "Borrowing available today", "money", "25000000", "0", "10000000000",
              "The most the bank can borrow today."),
        _info("funding_confirmed", "Funding confirmed as available", "yes or no", "1", "0", "1",
              "If this is No, CLEM stops advising anyone to wait."),
        _info("approval_minutes", "Time to approve", "minutes", "10", "0", "240",
              "Taken away from the cut-off to get the decide-by time."),
        _info("funding_minutes", "Time to borrow", "minutes", "10", "0", "240",
              "Taken away from the cut-off to get the decide-by time."),
        _info("move_minutes", "Time to move our own cash", "minutes", "10", "0", "240",
              "Used by the account plan for money from another of our accounts."),
        _info("confirm_minutes", "Time to confirm", "minutes", "10", "0", "240",
              "Taken away from the cut-off to get the decide-by time."),
        _info("reminder_minutes", "Reminder before the clock ends", "minutes", "10", "1", "120",
              "When CLEM reminds the case owner."),
        _info("approval_limit", "Largest total a checker can approve in one day", "money", "10000000", "0",
              "10000000000", "Everything that one checker approved today is added up. Above this, the on-call "
              "senior must approve."),
        _info("cash_buffer", "Cash we keep on every account", "money", "500000", "0", "1000000000",
              "Never offered as spare cash."),
        _info("realistic_loss_share", "Largest realistic cash loss in a stress test", "% of the balance", "50", "0",
              "100", "Used on the Stress page. A payment that needs a bigger loss than this to fail is called safe."),
        _info("fee_limit", "Largest bank fee on a receipt", "money", "50", "0", "1000",
              "A receipt that is short by no more than this is paid in full, and the rest is a bank charge."),
        _info("borrow_cutoff", "Last time to borrow", "time", "18", "0", "23.59",
              "Written as 17.30 for half past five. After it, the account plan does not offer borrowing."),
        _info("move_cutoff", "Last time to move our own cash", "time", "18", "0", "23.59",
              "Written as 17.30 for half past five."),
        _info("account_plan", "One plan for each account decides", "yes or no", "0", "0", "1",
              "No: each case has its own card. Yes: late receipts are judged together. A change works from the next "
              "start of the day."),
        _info("clearing_failure_limit", "Largest chance of failure for a fixed deadline", "%", "0", "0", "100",
              "0 means off. When it is on, the account plan advises action above this chance, whatever it costs."),
    )
}

# Without these, CLEM shows the shortfall but gives no advice.
NEEDED_FOR_ADVICE = (
    "overnight_rate", "late_fixed_cost", "late_interest_rate", "transfer_fee", "borrow_limit",
    "funding_confirmed", "approval_minutes", "funding_minutes", "confirm_minutes",
)


def current_settings(session: Session) -> dict[str, Setting]:
    latest = select(Setting).ext(distinct_on(Setting.key)).order_by(Setting.key, Setting.version.desc())
    return {row.key: row for row in session.scalars(latest)}


def setting_values(rows: dict[str, Setting]) -> dict[str, Decimal | None]:
    return {key: rows[key].value if key in rows else None for key in CATALOGUE}


PLANNER = "planner"  # the row in app_state that says if the plan decides today


def value_or_default(values: dict[str, Decimal | None], key: str) -> Decimal:
    value = values.get(key)
    return CATALOGUE[key].default if value is None else value
