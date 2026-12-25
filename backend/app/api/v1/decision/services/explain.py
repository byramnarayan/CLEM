"""
File:    app/api/v1/decision/services/explain.py
Feature: Decision card (4)
Purpose: The "How is this calculated?" notes for one decision card. They use the numbers saved with
         the card.
Moved:   from app/decision/explain.py. Only the imports changed.
"""
from datetime import datetime

from app.core.clock import show_time
from app.core.explain import note
from app.core.money import exact_money, show_money
from app.models import DecisionCard


def card_explained(card: DecisionCard) -> list[dict]:
    inputs, result = card.inputs, card.result
    if inputs["kind"] != "funding" or not inputs["payment"]:
        return _amount_note(inputs, result) if inputs["kind"] == "amount" and result["options"] else []
    notes = [_shortfall(inputs, result)]
    if result["shortfall"] > 0:
        notes.append(_chance(inputs, result))
    if result["cost_of_failing"] is not None:
        notes += [_failing(inputs, result), _break_even(inputs, result), _decide_by(inputs, result)]
        plan = next((o for o in result["options"] if o["id"] == "plan"), None)
        if plan:
            notes.append(_plan(inputs, plan))
    return notes


def _shortfall(inputs: dict, result: dict) -> dict:
    show = _show(inputs)
    planned = inputs["balance"] - inputs["certain"]
    late = [r for r in inputs["receipts"] if r["late"]]
    figures = [("Cash in the account when the card was made", show(inputs["balance"])),
               ("Payments up to this one, less approved funding", show(planned)),
               ("Expected receipts that are not late yet", show(sum(r["amount"] for r in inputs["receipts"]
                                                                   if not r["late"]))),
               ("Late receipts", show(sum(r["amount"] for r in late)))]
    if inputs["unscheduled"]:
        middle = sum(slot["middle"] for slot in inputs["unscheduled"])
        figures.append(("Unplanned cash, middle of the forecast", show(middle)))
    return note("Shortfall", "Cash in the account, minus every payment up to this one, plus the receipts that are "
                "expected in time. If that is below zero when the late money does not come, the gap is the shortfall.",
                [*figures, ("Shortfall", show(result["shortfall"]))],
                "It uses only the cash that banks have reported. A movement that a bank has not sent yet is not in it.")


def _chance(inputs: dict, result: dict) -> dict:
    if not inputs["feed_ok"] or inputs["many_late"]:
        figures = [("Reason", "The bank feed is silent" if not inputs["feed_ok"] else "Many receipts are late today")]
    else:
        figures = [(f"{f['party']}: past cases still missing after {f['waited']} minutes", str(f["cases"]))
                   for f in inputs["arrival_facts"]]
        figures += [(f"{f['party']}: of these, arrived in the next {f['left']} minutes", str(f["arrived"]))
                    for f in inputs["arrival_facts"]]
        figures += [(f"{f['party']}: where the history comes from",
                     f"{'Real' if f['history'] == 'real' else 'Made-up'} history, {f['history_cases']} cases")
                    for f in inputs["arrival_facts"] if f.get("history")]
    return note("Chance of a shortfall", "Count the past cases where money from this bank was as late as it is now. "
                "The share that still did not arrive in time is the chance. When history cannot be trusted, CLEM takes "
                "100%.", [*figures, ("Chance", f"{result['chance'] * 100:.0f}%"), *_careful(result)],
                "It is based on a small number of past cases. That is why the card also shows a likely range.")


def _careful(result: dict) -> list[tuple[str, str]]:
    """Older cards used the plain chance, and they do not have this figure."""
    if "chance_used" not in result:
        return []
    return [("Careful limit, used for the advice (95% sure it is not higher)", f"{result['chance_used'] * 100:.1f}%")]


def _failing(inputs: dict, result: dict) -> dict:
    show, s, payment = _show(inputs, exact=True), inputs["settings"], inputs["payment"]
    if not payment["hard_deadline"] and payment["late_charge"] is not None:
        return note("Cost if the payment is missed", "This payment may be late, so the cost is its agreed late charge.",
                    [("Late charge", show(payment["late_charge"]))], "It does not count harm to the relationship.")
    return note("Cost if the payment is missed", "The fixed cost of missing a deadline, plus one day of late interest "
                "on the shortfall: shortfall × rate ÷ 360.",
                [("Fixed cost (a setting)", show(s["late_fixed_cost"])),
                 ("Late interest rate (a setting)", f"{s['late_interest_rate']:g}% a year"),
                 ("Shortfall", show(result["shortfall"])), ("Cost", show(result["cost_of_failing"]))],
                "It counts one day only, and it does not count harm to the bank's name.")


def _break_even(inputs: dict, result: dict) -> dict:
    show = _show(inputs, exact=True)
    best = next((o for o in result["options"] if o["available"] and o["id"] != "wait"), None)
    if best is None or result["break_even"] is None:
        return note("When is acting worth it?", "The cost of the cheapest fix, divided by the cost of missing the "
                    "payment.", [("Cheapest fix", "None is available now")], "Without a fix there is no such number.")
    return note("When is acting worth it?", "The cost of the cheapest fix, divided by the cost of missing the payment. "
                "Acting is worth it when the chance of a shortfall is higher than this.",
                [(f"Cheapest fix: {best['label']}", show(best["cost_if_needed"])),
                 ("Cost if the payment is missed", show(result["cost_of_failing"])),
                 ("Acting is worth it above", f"{result['break_even'] * 100:.1f}%"),
                 ("Chance of a shortfall now", f"{result['chance'] * 100:.0f}%"), *_careful(result)],
                f"The prices are the bank's own settings (borrowing at {inputs['settings']['overnight_rate']:g}% a "
                "year), not live market prices.")


def _decide_by(inputs: dict, result: dict) -> dict:
    s = inputs["settings"]
    figures = [("The payment is due at", show_time(datetime.fromisoformat(inputs["payment"]["due_at"])))]
    figures += [(name, f"{s[key]:g} minutes") for name, key in (
        ("Time to approve (a setting)", "approval_minutes"), ("Time to fund (a setting)", "funding_minutes"),
        ("Time to confirm (a setting)", "confirm_minutes"))]
    if "joint" in inputs:
        return _source_times(figures, result)
    if not inputs["feed_ok"]:
        figures.append(("The bank feed went silent at", show_time(datetime.fromisoformat(inputs["feed_silent_at"]))))
    return note("Decide by", "The time the payment is due, minus the time people need to approve, fund and confirm. If "
                "the bank feed is silent, waiting has no value, so the time is not later than that moment.",
                [*figures, ("Decide by", show_time(datetime.fromisoformat(result["decide_by"])))],
                "The times are usual times. A slow bank can need longer.")


def _source_times(figures: list, result: dict) -> dict:
    times = [(f"{o['label']}: decide by", show_time(datetime.fromisoformat(o["decide_by"])))
             for o in result["options"] if o.get("decide_by")]
    return note("Decide by", "Each source of money has its own time: the time the payment is due, minus the time "
                "people need to approve, fund and confirm, and never after the last time of that source. The plan uses "
                "the time of the cheapest source.",
                [*figures, *times, ("Decide by", show_time(datetime.fromisoformat(result["decide_by"])))],
                "The times are usual times. A slow bank can need longer.")


def _plan(inputs: dict, plan: dict) -> dict:
    show = _show(inputs, exact=True)
    return note("Combined plan", "No single source is enough, so CLEM tries every useful mix of our own accounts, "
                "borrowing and payments that may leave later. It takes the cheapest mix. When two cost the same, it "
                "takes the one with fewer parts.",
                [*((p["label"], show(p["cost"])) for p in plan["parts"]), ("Whole plan", show(plan["cost_if_needed"]))],
                "Each account keeps its safety buffer and the cash for its own planned payments. Unplanned payments "
                "bigger than the forecast are not covered.")


def _amount_note(inputs: dict, result: dict) -> list[dict]:
    show = _show(inputs)
    planned = inputs["scheduled"]
    return [note("Amount at risk", "The amount on the payment, minus the amount in the schedule.",
                 [("The payment says", show(inputs["amount"])),
                  ("The schedule says", "Nothing was planned" if planned is None else show(planned)),
                  ("Amount at risk", show(result["shortfall"])),
                  ("Cost of a short hold (a setting)", show(inputs["settings"]["hold_cost"]))],
                 "The schedule itself can be wrong. That is why a person checks it.")]


def _show(inputs: dict, exact: bool = False):
    return lambda value: (exact_money if exact else show_money)(value, inputs["currency"])
