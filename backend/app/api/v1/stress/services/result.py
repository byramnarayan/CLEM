"""
File:    app/api/v1/stress/services/result.py
Feature: Stress the day (10)
Purpose: Turns two plays of the day into one plain answer for each payment.
Moved:   from app/stress/calculate/result.py. Only the imports changed.
"""
from decimal import Decimal

from app.api.v1.stress.services.bad_day_test import make_plan, play
from app.api.v1.stress.services.problems import Problems, notes

PAYS, FAILS, CANNOT_CONFIRM = "pays", "fails", "cannot_confirm"


def test_day(picture: dict, problems: Problems) -> dict:
    """The answer for each payment, with the problems. Everything is worked out from the picture alone."""
    before, after = _answers(picture), _answers(picture, problems)
    accounts = {a["id"]: a for a in picture["accounts"]}
    payments = []
    for flow in sorted((f for f in picture["flows"] if f["direction"] == "out"), key=lambda f: (f["due_at"], f["id"])):
        answer, short = after[flow["id"]]
        payments.append({
            "id": flow["id"], "reference": flow["reference"], "party": flow["party"], "kind": flow["kind"],
            "amount": float(flow["amount"]), "due_at": flow["due_at"], "fixed": flow["fixed"],
            "account": accounts[flow["account_id"]]["name"], "currency": accounts[flow["account_id"]]["currency"],
            "answer": answer, "short": float(short),
            "already": answer != PAYS and before[flow["id"]][0] == FAILS,
        })
    return {"now": picture["now"], "payments": payments, "notes": notes(picture, problems),
            "headline": _headline(payments)}


test_day.__test__ = False  # a name for people, not a pytest test


def _answers(picture: dict, problems: Problems = Problems()) -> dict[int, tuple[str, Decimal]]:
    plan = make_plan(picture, problems)
    seen, blind = play(plan, True), play(plan, False)
    answers = {}
    for payment, short in blind.items():
        if not short and not seen[payment]:
            answers[payment] = PAYS, short
        elif short and seen[payment]:
            answers[payment] = FAILS, seen[payment]
        else:  # it depends on money that nobody can see
            answers[payment] = CANNOT_CONFIRM, max(short, seen[payment])
    return answers


def _headline(payments: list[dict]) -> str:
    if not payments:
        return "No payments are left today, so there is nothing to test."
    fails = sum(p["answer"] == FAILS for p in payments)
    unsure = sum(p["answer"] == CANNOT_CONFIRM for p in payments)
    if not fails and not unsure:
        return "Every payment still has enough cash."
    parts = [f"{fails} of {len(payments)} payments would fail"] if fails else []
    if unsure:
        parts.append(f"{unsure} cannot be confirmed" if fails else
                     f"{unsure} of {len(payments)} payments cannot be confirmed")
    return ", and ".join(parts) + "."
