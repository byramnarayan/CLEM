"""
File:    app/api/v1/stress/services/explain.py
Feature: Stress the day (10)
Purpose: The "How is this calculated?" notes on the stress page.
Moved:   from app/stress/explain.py. Only the imports changed.
"""
from decimal import Decimal

from app.api.v1.stress.services.weakest_point_finder import smallest_problems
from app.core.explain import note
from app.core.money import show_money


def stress_explained(picture: dict) -> list[dict]:
    balances = [(f"Cash now in {a['name']}", show_money(a["balance"], a["currency"])) for a in picture["accounts"]]
    waiting = [f for f in picture["flows"] if f["direction"] == "in"]
    late = [f for f in waiting if f["late"]]
    counts = [("Receipts still expected on time", str(len(waiting) - len(late))),
              ("Receipts already late, so not counted", str(len(late))),
              ("Payments still to leave", str(sum(f["direction"] == "out" for f in picture["flows"])))]
    return [
        note("Pays, fails or cannot confirm",
             "Start with the cash in each account now. Go through the day in time order: add each receipt that is "
             "still expected, and take away each payment. A payment that is bigger than the cash left at that moment "
             "fails, and its cash stays for the next one. The amount short is the payment minus that cash.",
             balances + counts,
             "This page shows planned cash only. The live decision cards also use the chance that late money arrives "
             "and a forecast of unplanned cash, so the two can give different answers."),
        _room_note(picture),
    ]


def _room_note(picture: dict) -> dict:
    share = Decimal(picture["realistic_share"])
    first = next((r for r in smallest_problems(picture) if r["room"] is not None), None)
    figures = [("Largest realistic loss (a setting)", f"{share.normalize():f}% of the cash in the account now")]
    if first:
        balance = next(Decimal(a["balance"]) for a in picture["accounts"] if a["name"] == first["account"])
        figures = [(f"Payment {first['reference']}", show_money(first["amount"], first["currency"])),
                   ("Cash in its account now", show_money(balance, first["currency"])),
                   ("It still pays if this much leaves", show_money(first["room"], first["currency"])),
                   *figures, ("So the largest realistic loss here is",
                              show_money(balance * share / 100, first["currency"]))]
    return note("The smallest problem that breaks a payment",
                "Take away more and more cash from the account until this payment is the one that fails. Also leave "
                "out each receipt by itself, and then each pair, and see if the payment fails.",
                figures, "Only one problem or a pair is tried. Three or more problems at once are not tested.")
