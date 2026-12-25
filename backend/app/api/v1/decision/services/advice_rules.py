"""
File:    app/api/v1/decision/services/advice_rules.py
Feature: Decision card (4)
Purpose: Turns facts into one recommendation. There is no AI here: the same input gives the same
         card. Everything the engine uses is in `inputs`, which is saved with the card. That is how
         any past card can be rebuilt and checked.
Moved:   from app/decision/engine.py. Only the imports changed.
"""
from datetime import datetime, timedelta
from zlib import crc32

from app.api.v1.decision.services.cost_calculator import failing_cost, funding_options
from app.api.v1.decision.services.funding_plan import combine, plan_label
from app.api.v1.decision.services.planner.joint_risk import joint_view
from app.api.v1.decision.services.planner.sources import plan_options, usual_decide_by
from app.api.v1.estimates.services.balance_projector import Receipt, project
from app.core.clock import show_time
from app.core.money import show_money
from app.core.settings_store import CATALOGUE, NEEDED_FOR_ADVICE

WAIT, ACT, ACCEPT = "wait", "act", "accept_risk"
HOLD, NONE, NO_ADVICE = "hold", "no_action", "no_advice"
CHECK_FUNDING = "check_funding"  # the gap is covered by approved money that nobody can see yet


def decide_funding(inputs: dict) -> dict:
    """The card for a payment that may be short of cash."""
    now = datetime.fromisoformat(inputs["now"])
    currency, payment, settings = inputs["currency"], inputs["payment"], inputs["settings"]
    # Older cards do not have these figures, and they must be rebuilt exactly as they were.
    funding = {"committed_funding": inputs["committed"], "not_confirmed": inputs["not_confirmed"]} \
        if "committed" in inputs else {}
    unseen = inputs.get("not_confirmed", 0)
    if payment is None:
        if unseen:
            return _check_funding(inputs, unseen, notes=_notes(inputs), **funding)
        return _card(NONE, "No action needed. No payment is waiting on this account.", **funding)

    strict = not inputs["feed_ok"] or inputs["many_late"]
    receipts = [Receipt(**r) for r in inputs["receipts"]]
    if strict:  # assume that missing money will not arrive
        receipts = [Receipt(r.id, r.label, r.amount, r.late, 0, 0, 0) if r.late else r
                    for r in receipts]
    joint = "joint" in inputs  # an account plan: late receipts are judged together
    if joint:
        view = joint_view(inputs["certain"], receipts, sum(s["middle"] for s in inputs["unscheduled"]))
    else:
        view = project(inputs["certain"], receipts, inputs["unscheduled"], crc32(payment["reference"].encode()))
    # With little history an average is too hopeful, so advice uses the careful end of the range (one-sided 95%).
    careful = "careful" in inputs
    chance = view.high if careful else view.chance
    amount = round(view.shortfall, 2)
    due = datetime.fromisoformat(payment["due_at"])
    figures = {
        "shortfall": amount,
        "causes": view.causes,
        "chance": round(view.chance, 4),
        "chance_low": round(view.low, 4),
        "chance_high": round(view.high, 4),
        "notes": _notes(inputs),
        **funding,
        **({"chance_used": round(chance, 4)} if careful else {}),
        **({"groups": view.groups} if joint else {}),
    }
    if amount <= 0 and (unseen or inputs.get("too_late")):
        return _check_funding(inputs, unseen, **figures)
    if amount <= 0:
        return _card(NONE, f"No action needed. {payment['reference']} has enough cash.", **figures)

    missing = [CATALOGUE[key].label for key in NEEDED_FOR_ADVICE if settings.get(key) is None]
    if missing:
        figures["notes"].insert(0, f"No advice, because this setting is missing: {', '.join(missing)}")
        return _card(NO_ADVICE, f"{show_money(amount, currency)} short at {show_time(due)}. "
                                "A person must decide.", **figures)

    fail = failing_cost(amount, payment, settings)
    options, plan = plan_options(amount, inputs) if joint else (
        funding_options(amount, inputs["spare_cash"], settings, currency), None)
    if not joint and not options[0]["available"] and "sources" in inputs:  # one source is not enough, so join several
        plan = combine(amount, inputs)
        if plan["parts"] and not plan["missing"]:
            options.insert(0, {
                "id": "plan", "label": plan_label(plan["parts"], amount, currency), "cost_if_needed": plan["cost"],
                "cost_if_not_needed": plan["cost"], "available": True, "why_not": None, "parts": plan["parts"]})
    best = options[0] if options[0]["available"] else None
    needed_minutes = sum(settings[k] for k in ("approval_minutes", "funding_minutes", "confirm_minutes"))
    decide_by = due - timedelta(minutes=needed_minutes)
    if joint:
        decide_by = datetime.fromisoformat(best["decide_by"]) if best else usual_decide_by(inputs)
    if not inputs["feed_ok"]:
        # We would not see the money land, so waiting has had no value since the feed stopped.
        decide_by = min(decide_by, datetime.fromisoformat(inputs["feed_silent_at"]))

    break_even = best["cost_if_needed"] / fail if best and fail > 0 else None
    check_first = inputs.get("held_debits", {}).get("check_first", 0)
    bad_statement = "statement_failed" in inputs
    unsure = _why_unsure(inputs)
    options.append({
        "id": "wait",
        "label": "Wait and accept the risk",
        "cost_if_needed": fail,
        "cost_if_not_needed": 0.0,
        "available": not check_first and not bad_statement and not unsure,
        "why_not": (f"A held debit of {show_money(check_first, currency)} must be checked first"
                    if check_first else "The bank statement does not agree with the balance" if bad_statement
                    else unsure),
    })
    figures |= {
        "options": [{**o, "cost_if_needed": round(o["cost_if_needed"], 2),
                     "cost_if_not_needed": round(o["cost_if_not_needed"], 2)} for o in options],
        "break_even": None if break_even is None else round(break_even, 6),
        "cost_of_failing": round(fail, 2),
        "decide_by": decide_by.isoformat(),
        "confidence": _confidence(view.low, view.high, break_even),
    }
    if joint:
        loss = chance * fail
        figures |= {"expected_loss": round(loss, 2),
                    "avoidable_loss": round(max(0.0, loss - best["cost_if_needed"]), 2) if best else 0.0}
    if best is None:
        figures["notes"].insert(0, "No option can cover this shortfall. Ask the on-call senior.")
        if plan:
            figures["missing"], figures["found"] = plan["missing"], plan["parts"]
            figures["notes"][0] = _not_enough(plan, currency)
        return _card(NO_ADVICE, f"{show_money(amount, currency)} short at {show_time(due)}. "
                                "No funding option is available.", **figures)

    # The balance may be too high with an unchecked debit or a wrong statement, so accepting the risk is not offered.
    most = settings.get("clearing_failure_limit") or 0  # zero means that this limit is off
    too_likely = joint and most > 0 and payment["hard_deadline"] and chance * 100 > most
    worth_acting = check_first or bad_statement or unsure or too_likely or chance > break_even
    can_wait = inputs["feed_ok"] and settings["funding_confirmed"] >= 1 and now < decide_by
    if not worth_acting:
        return _card(ACCEPT, "Wait and accept the risk", option="wait", amount=amount, **figures)
    if can_wait:
        return _card(WAIT, f"Wait. Decide by {show_time(decide_by)}", option=best["id"],
                     amount=amount, **figures)
    return _card(ACT, best["label"], option=best["id"], amount=amount, **figures)


def decide_payment_amount(inputs: dict) -> dict:
    """The card for an outgoing payment that does not match its schedule."""
    currency, actual, planned = inputs["currency"], inputs["amount"], inputs["scheduled"]
    release = datetime.fromisoformat(inputs["release_at"])
    hold_cost = inputs["settings"].get("hold_cost")
    if planned is None:
        excess, notes = actual, ["No expected payment was found. A person must confirm it."]
    else:
        excess = round(actual - planned, 2)
        notes = [f"The schedule says {show_money(planned, currency)}. "
                 f"The payment says {show_money(actual, currency)}."]
    if inputs["hard_deadline"]:
        notes.append("This payment has a fixed deadline, so holding it can also cause harm. "
                     "The on-call senior owns this case.")
    if hold_cost is None:
        return _card(NO_ADVICE, "Check this payment. The cost of holding it is not set.", notes=notes)

    at_risk = abs(excess)
    options = [
        {"id": "hold", "label": "Hold the payment", "cost_if_needed": hold_cost,
         "cost_if_not_needed": hold_cost, "available": True, "why_not": None},
        {"id": "release", "label": f"Release {show_money(actual, currency)}",
         "cost_if_needed": at_risk, "cost_if_not_needed": 0.0, "available": True, "why_not": None},
    ]
    return _card(HOLD, "Hold this payment and check the amount", option="hold", amount=at_risk,
                 options=options, notes=notes, shortfall=at_risk, scheduled=planned, actual=actual,
                 break_even=round(hold_cost / at_risk, 8) if at_risk else None,
                 cost_of_failing=at_risk, decide_by=release.isoformat())


def decide(inputs: dict) -> dict:
    return decide_payment_amount(inputs) if inputs["kind"] == "amount" else decide_funding(inputs)


def _check_funding(inputs: dict, unseen: float, **figures) -> dict:
    """The money is approved, so nobody may borrow it again. But the payment is not safe."""
    payment, currency = inputs["payment"], inputs["currency"]
    of = f" for {payment['reference']}" if payment else ""
    if unseen:
        return _card(CHECK_FUNDING, f"Not confirmed: {show_money(unseen, currency)} of funding{of}. Call the lender",
                     **figures)
    return _card(CHECK_FUNDING, f"{show_money(inputs['too_late'], currency)} of funding{of} may come after the "
                                "deadline. Call the lender", **figures)


def _not_enough(plan: dict, currency: str) -> str:
    """A part of the money is never shown as a solution."""
    late = "" if plan["in_time"] else " Borrowed or moved cash would now arrive after the deadline."
    return (f"All sources together cover {show_money(plan['covered'], currency)}. "
            f"{show_money(plan['missing'], currency)} is still missing.{late} The on-call senior must decide.")


def _card(advice: str, headline: str, **figures) -> dict:
    empty = {"option": None, "amount": 0.0, "shortfall": 0.0, "causes": [], "options": [],
             "break_even": None, "cost_of_failing": None, "decide_by": None, "confidence": None,
             "chance": None, "chance_low": None, "chance_high": None, "notes": []}
    return {**empty, **figures, "advice": advice, "headline": headline}


def _confidence(low: float, high: float, break_even: float | None) -> str | None:
    if break_even is None:
        return None
    return "solid" if low > break_even or high < break_even else "close call"


def _why_unsure(inputs: dict) -> str | None:
    """Money may have moved that is not in the balance. Then nobody may accept the risk on this account."""
    rows = inputs.get("missing_rows", {}).get("movements", 0)
    if rows:
        return f"Bank movements of this account that wait in quarantine: {rows}"
    if "old_opening" in inputs:
        return f"The opening balance is of {inputs['old_opening']}, so later days are not in it"
    return None


def _notes(inputs: dict) -> list[str]:
    notes = []
    if missing := sum(inputs.get("missing_rows", {}).values()):
        notes.append(f"The data of this account is not complete. Rows in quarantine: {missing}. They are not counted.")
    if "old_opening" in inputs:
        notes.append(f"The opening balance is of {inputs['old_opening']}. Load the opening balance of today.")
    if not inputs["feed_ok"]:
        notes.append("We cannot see arrivals. The feed is silent, so CLEM assumes the missing "
                     "money will not come.")
    elif inputs["many_late"]:
        notes.append("Many receipts are late today, so history is not a safe guide. CLEM assumes "
                     "the missing money will not come.")
    held, currency = inputs.get("held_debits", {}), inputs["currency"]
    if inputs.get("not_confirmed"):
        notes.append(f"Approved funding of {show_money(inputs['not_confirmed'], currency)} is not confirmed. No bank "
                     "record shows it. It is not in the balance, and it cannot be borrowed again.")
    if "statement_failed" in inputs:
        notes.append(f"The statement check failed. {inputs['statement_failed']} A senior can check it with the bank.")
    if held.get("too_high"):
        notes.append(f"Cash may be too high by {show_money(held['too_high'], currency)}. "
                     "Held debits are not in the balance.")
    if held.get("later_day"):
        notes.append(f"Debits of {show_money(held['later_day'], currency)} are dated tomorrow or later. "
                     "They are not in today's balance.")
    if held.get("earlier_day"):
        notes.append(f"Debits of {show_money(held['earlier_day'], currency)} from an earlier day are held. "
                     "They may already be in the opening balance.")
    for item in inputs["arrival_facts"]:
        if item["based_on"] == "no history":
            notes.append(f"No past cases for {item['party']}. CLEM assumes the money will not come.")
        elif item["based_on"] == "similar banks":
            notes.append(f"{item['party']} has few past cases, so similar banks were used.")
    if inputs["unscheduled"]:
        notes.append(f"Unscheduled cash was forecast with {inputs['forecast_model']}.")
    return notes
