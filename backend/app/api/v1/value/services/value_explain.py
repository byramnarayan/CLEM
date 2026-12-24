"""
File:    app/api/v1/value/services/value_explain.py
Feature: Value (8)
Purpose: The "How is this calculated?" notes for the figures on the value page.
Moved:   from app/value/explain.py. Only the imports changed.
"""
from app.core.explain import note
from app.core.money import exact_money, show_money
from app.core.settings_store import CATALOGUE


def value_explained(totals: list[dict], settings: dict) -> list[dict]:
    notes = []
    for t in totals:
        def show(name: str, currency=t["currency"], figures=t) -> str:
            return exact_money(figures[name]["amount"], currency)

        def cases(name: str, figures=t) -> str:
            return str(len(figures[name]["cases"]))

        end = f" ({t['currency']})" if len(totals) > 1 else ""
        notes += [
            note(f"Cash at risk now{end}", "Add the shortfalls of the open cases that have no approved fix and no "
                 "confirmed result.", [("Cases", cases("at_risk_now")), ("Cash at risk now", show("at_risk_now"))],
                 "Two cases about the same payment are counted once."),
            note(f"Cost of the fixes{end}", "Add the price of every fix that two people approved: the borrowing cost, "
                 "the transfer fees and the late charges of payments that we delayed.",
                 [*_prices(settings, ("overnight_rate", "transfer_fee"), t["currency"]),
                  ("Approved fixes", cases("fix_cost")), ("Cost of the fixes", show("fix_cost"))],
                 "Each fix keeps the price from the card that people approved. A later change of a setting does not "
                 "change it."),
            note(f"Cost avoided{end}", "For each payment that really would have failed: the cost of missing it, minus "
                 "the cost of the fix.",
                 [*_prices(settings, ("late_fixed_cost", "late_interest_rate"), t["currency"]),
                  ("Payments saved", cases("cost_avoided")), ("Cost avoided", show("cost_avoided"))],
                 "It counts only after the bank confirms that the money did not come in time. A fix that was not "
                 "needed adds nothing."),
            note(f"Cost of missed payments{end}", "Add the cost of missing each payment that failed.",
                 [("Payments missed", cases("cost_of_misses")), ("Cost of missed payments", show("cost_of_misses"))],
                 "It is worked out from our settings. It is not a bill from the other bank."),
            note(f"Average time to decide{end}", "The minutes from the moment a case opened until two people had "
                 "decided, added up and divided by the number of decisions.",
                 [("Decisions", cases("minutes_to_decide")),
                  ("Average", "None yet" if t["minutes_to_decide"]["average"] is None
                   else f"{t['minutes_to_decide']['average']} minutes")],
                 "It uses the demo clock, which people can move forward, so it is not a real working time."),
        ]
    return notes


def _prices(settings: dict, keys: tuple[str, ...], currency: str) -> list[tuple[str, str]]:
    return [(f"{CATALOGUE[k].label} (a setting)", "Not set" if settings.get(k) is None else
             show_money(settings[k], currency) if CATALOGUE[k].unit == "money" else
             f"{settings[k].normalize():f} {CATALOGUE[k].unit}") for k in keys]
