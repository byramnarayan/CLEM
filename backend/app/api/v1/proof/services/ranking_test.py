"""
File:    app/api/v1/proof/services/ranking_test.py
Feature: Proof (9)
Purpose: Does CLEM's order help? On 20 made-up mornings it is compared with "largest first" and "oldest first". The same
         rules as the real plan are used, and mornings where CLEM is wrong are shown too.
"""
from functools import lru_cache

from app.api.v1.decision.services.planner.account_plan import at_risk, make_plan, rank
from app.api.v1.estimates.services.arrival_chance import arrival_chance
from app.api.v1.proof.services.ranking_cases import MORNINGS, Account, Morning
from app.core.settings_store import CATALOGUE

M, NOW, DAY = 1_000_000, "13:15", "2026-01-05T"
METHODS = ("clem", "largest", "oldest")
LATE_CHARGE = 500.0  # for a payment that may be late


@lru_cache
def ranking_test() -> dict:
    """The rules are fixed and use no model, so the answer is always the same."""
    rows = [_row(morning) for morning in MORNINGS]
    return {"cases": rows, "right": {m: sum(r["right"][m] for r in rows) for m in METHODS}, "total": len(rows)}


ranking_test.__test__ = False  # a name for people, not a pytest test


def _row(morning: Morning) -> dict:
    chosen = {"clem": _clem_first(morning), "largest": _first(morning, lambda r: r.amount),
              "oldest": _first(morning, lambda r: r.minutes)}
    losses = {a.name: real_loss(a) for a in morning.accounts}
    worst = max(losses.values())
    answers = sorted(name for name, loss in losses.items() if loss == worst)
    return {"story": morning.story, "right_answer": " or ".join(answers), "chosen": chosen, "losses": losses,
            "right": {method: name in answers for method, name in chosen.items()}}


def real_loss(account: Account) -> float:
    """What it really cost when nobody did anything, after the end of the day."""
    if account.payment is None:
        return 0.0
    gap = max(0.0, account.payment - account.cash - sum(r.amount for r in account.late if r.comes)) * M
    if not gap:
        return 0.0
    if not account.fixed:
        return LATE_CHARGE
    rate = float(CATALOGUE["late_interest_rate"].default)
    return round(float(CATALOGUE["late_fixed_cost"].default) + gap * rate / 100 / 360, 2)


def _first(morning: Morning, size) -> str:
    return max(((size(r), -position, a.name) for position, a in enumerate(morning.accounts) for r in a.late))[2]


def _clem_first(morning: Morning) -> str:
    """CLEM does not know which money comes. It sees only the cash, the plan and the history."""
    def order(account: Account) -> tuple:
        risky = [r for r in make_plan(_facts(account))["payments"] if at_risk(r)]
        return min(map(rank, risky)) if risky else (3, 0.0, 0.0)
    return min(morning.accounts, key=order).name


def _facts(account: Account) -> dict:
    receipts = []
    for number, late in enumerate(account.late, start=1):
        seen, missed = late.history
        # A past receipt that came in time took a little longer than now. The others came much later.
        delays = [late.minutes + 5] * (seen - missed) + [late.minutes + 10_000] * missed
        view = arrival_chance(delays, [], late.minutes, 60)
        receipts.append({"id": number, "label": f"{account.name}{number}", "amount": late.amount * M, "late": True,
                         "chance": view.chance, "low": view.low, "high": view.high})
    settings = {key: float(s.default) for key, s in CATALOGUE.items()}
    payments = [] if account.payment is None else [{
        "kind": "funding", "now": _at(NOW), "account": account.name, "currency": "USD", "balance": account.cash * M,
        "certain": round((account.cash - account.payment) * M, 2), "committed": 0.0, "not_confirmed": 0.0,
        "too_late": 0.0, "payment": {
            "id": 1, "reference": "PAY", "party": "Payee", "amount": account.payment * M, "due_at": _at(account.due),
            "hard_deadline": account.fixed, "late_charge": None if account.fixed else LATE_CHARGE},
        "receipts": receipts, "arrival_facts": [], "unscheduled": [], "forecast_model": "none", "feed_ok": True,
        "feed_silent_at": _at("18:00"), "many_late": False, "sources": [], "delays": [], "later": [],
        "spare_cash": {"account": None, "account_id": None, "amount": 0.0}, "settings": settings, "careful": True}]
    return {"account_id": 1, "account": account.name, "currency": "USD", "now": _at(NOW), "payments": payments,
            "borrow_left": settings["borrow_limit"], "cutoffs": {"borrow": _at("18:00"), "own_cash": _at("18:00")},
            "reserved": {"borrow": 0.0, "accounts": {}}}


def _at(clock: str) -> str:
    return f"{DAY}{clock}:00+05:30"
