"""
File:    app/api/v1/decision/services/cost_calculator.py
Feature: Decision card (4)
Purpose: What each option costs, if it turns out to be needed and if it does not.
Moved:   from app/decision/costs.py. Only the imports changed.
"""
from app.core.money import show_money

DAYS_IN_YEAR = 360
FUNDING = ("borrow", "own_cash", "plan")  # options that bring cash to the payment


def borrowing_cost(amount: float, rate: float) -> float:
    return amount * rate / 100 / DAYS_IN_YEAR


def failing_cost(amount: float, payment: dict, settings: dict) -> float:
    """A flexible payment has its own late charge. A fixed deadline has a penalty and interest."""
    if not payment["hard_deadline"] and payment["late_charge"] is not None:
        return payment["late_charge"]
    interest = amount * settings["late_interest_rate"] / 100 / DAYS_IN_YEAR
    return settings["late_fixed_cost"] + interest


def funding_options(amount: float, spare: dict, settings: dict, currency: str) -> list[dict]:
    """Ways to fix the shortfall, cheapest first. Unavailable ones say why."""
    borrow = borrowing_cost(amount, settings["overnight_rate"])
    confirmed = settings["funding_confirmed"] >= 1
    options = [
        {
            "id": "borrow",
            "label": f"Borrow {show_money(amount, currency)}",
            "cost_if_needed": borrow,
            "cost_if_not_needed": borrow,
            "available": confirmed and amount <= settings["borrow_limit"],
            "why_not": None if confirmed and amount <= settings["borrow_limit"] else (
                f"Only {show_money(settings['borrow_limit'], currency)} can be borrowed today"
                if confirmed else "Funding is not confirmed as available"),
        },
        {
            "id": "own_cash",
            "label": f"Move {show_money(amount, currency)} from {spare['account'] or 'our own account'}",
            "cost_if_needed": settings["transfer_fee"],
            "cost_if_not_needed": settings["transfer_fee"],
            "available": spare["amount"] >= amount,
            "why_not": None if spare["amount"] >= amount else (
                f"Only {show_money(spare['amount'], currency)} is spare in our other accounts"),
        },
    ]
    return sorted(options, key=lambda o: (not o["available"], o["cost_if_needed"]))
