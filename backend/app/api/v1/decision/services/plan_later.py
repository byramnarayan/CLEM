"""
File:    app/api/v1/decision/services/plan_later.py
Feature: Decision card (4)
Purpose: Can a payment that we delay still be paid later today? If not, it must not be delayed.
Moved:   from app/decision/plan/later.py. Only the imports changed.
"""
def new_times(group: tuple[dict, ...], later: list[dict]) -> dict[int, str] | None:
    """
    The new time for each delayed payment, or None when one of them cannot be paid today.

    After the plan, the account is counted as empty at the deadline. So a delayed payment needs cash that is
    planned for later today, and it must leave enough for every other payment after it.
    """
    moves = [(m["at"], round(m["amount"] * 100)) for m in later]
    times = {}
    for payment in sorted(group, key=lambda d: (d["amount"], d["id"])):
        amount = round(payment["amount"] * 100)
        moment = _first_moment(amount, moves)
        if moment is None:
            return None
        times[payment["id"]] = moves[moment][0]
        moves.insert(moment + 1, (moves[moment][0], -amount))
    return times


def _first_moment(amount: int, moves: list[tuple[str, int]]) -> int | None:
    """The first planned movement after which the cash never falls below this amount."""
    cash, balances = 0, []
    for _, change in moves:
        cash += change
        balances.append(cash)
    return next((i for i in range(len(moves)) if min(balances[i:]) >= amount), None)
