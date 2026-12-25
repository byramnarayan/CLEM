"""
File:    app/api/v1/simulator/services/day_plan.py
Feature: Demo bank (12)
Purpose: The demo day: what the bank expects, and what the simulated bank will really do.
Moved:   from app/simulator/day_plan.py. Only the imports changed.
"""
from datetime import date, datetime

from app.core.clock import at_local
from app.models import SimEvent

START_CLOCK = "12:30"

# reference, account, party, direction, kind, amount, due, hard deadline, late charge
EXPECTED = [
    ("ALD-10221", "NOSTRO-USD-1", "Aldgate Bank", "in", "FX settlement", "1500000", "09:30", False, None),
    ("SUP-7710", "NOSTRO-USD-1", "Fenwick Trust", "out", "Supplier payment", "700000", "11:00", False, "300"),
    ("KST-88210", "NOSTRO-USD-1", "Kestrel Bank", "in", "FX settlement", "6000000", "13:00", False, None),
    ("CLR-4471", "NOSTRO-USD-1", "Continental Clearing", "out", "Clearing payment", "8000000", "14:30", True, None),
    ("ALD-10260", "NOSTRO-USD-1", "Aldgate Bank", "in", "Trade settlement", "2400000", "15:30", False, None),
    ("SUP-7715", "NOSTRO-USD-1", "Fenwick Trust", "out", "Supplier payment", "2000000", "16:30", False, "500"),
    ("JUN-3301", "OPS-USD-1", "Juniper Bank", "in", "Loan repayment", "400000", "10:30", False, None),
    ("OAK-5120", "OPS-USD-1", "Oakhurst Bank", "out", "Vendor batch", "1400000", "15:00", False, "400"),
    ("MRG-9004", "CUSTODY-USD-1", "Summit Exchange", "in", "Trade settlement", "1000000", "11:30", False, None),
    ("INT-2207", "CUSTODY-USD-1", "Lender Group Agent", "out", "Loan interest", "7800000", "16:00", False, "2000"),
    ("MRG-9011", "CUSTODY-USD-1", "Summit Exchange", "out", "Margin call", "3000000", "17:00", True, None),
]

# When expected receipts really arrive. Kestrel's $6M comes far too late on purpose.
ARRIVALS = {"ALD-10221": "09:34", "JUN-3301": "10:45", "MRG-9004": "11:31", "KST-88210": "17:20",
            "ALD-10260": "15:36", "EXT-1003": "16:40", "EXT-1002": "15:32", "EXT-1004": "17:10"}
# The second demo day. Two late receipts leave the $14M payment short only when both stay away. A larger late receipt on
# another account hurts nothing. The $5M never comes by itself, so a person can load the file of the bank.
CUSTODY, OPERATIONS = "CUSTODY-USD-1", "OPS-USD-1"
TWO_LATE = [row for row in EXPECTED if row[0] in ("ALD-10221", "SUP-7710", "JUN-3301", "OAK-5120", "MRG-9004")] + [
    ("EXT-1001", CUSTODY, "Marlow Savings", "in", "Trade settlement", "5000000", "12:45", False, None),
    ("EXT-1003", CUSTODY, "Aldgate Bank", "in", "Trade settlement", "4000000", "12:45", False, None),
    ("EXT-2001", CUSTODY, "Continental Clearing", "out", "Clearing payment", "14000000", "14:00", True, None),
    ("EXT-1002", CUSTODY, "Fenwick Trust", "in", "Trade settlement", "11000000", "15:30", False, None),
    ("EXT-1004", OPERATIONS, "Juniper Bank", "in", "Loan repayment", "9000000", "12:45", False, None),
]
DEMO_DAYS = [
    {"id": "usual", "name": "One late receipt", "help": "$6M is late, and an $8M payment needs it."},
    {"id": "two_late", "name": "Two late receipts", "help": "Two receipts are late together. One plan for the account "
     "decides on this day."},
]
PLANS = {"usual": EXPECTED, "two_late": TWO_LATE}

QUEUE_TIMES = {"INT-2207": "14:45"}  # when the payment enters the release queue


def expected_events(day: date, name: str = "usual") -> list[dict]:
    rows = []
    for ref, account, party, direction, kind, amount, due, hard, charge in PLANS[name]:
        rows.append({
            "reference": ref, "account": account, "currency": "USD", "counterparty": party,
            "direction": direction, "kind": kind, "amount": amount,
            "due_at": at_local(day, due).isoformat(), "hard_deadline": hard, "late_charge": charge})
    return rows


def planned_events(day: date, unscheduled: list[float], name: str = "usual") -> list[SimEvent]:
    """Everything the simulated bank will do, in time order."""
    plan: list[SimEvent] = []

    def add(moment: datetime, kind: str, label: str, payload: dict) -> None:
        plan.append(SimEvent(due_at=moment, kind=kind, label=label, payload=payload, done=False))

    for ref, account, party, direction, _, amount, due, hard, _ in PLANS[name]:
        if direction == "in":
            if ref in ARRIVALS:
                add(at_local(day, ARRIVALS[ref]), "cash", ref,
                    cash(account, "in", amount, ref, party))
        else:
            add(at_local(day, due), "settle", ref, {"account": account, "reference": ref, "party": party})
        if ref in QUEUE_TIMES:
            add(at_local(day, QUEUE_TIMES[ref]), "instruction", ref,
                instruction(account, amount, ref, party, at_local(day, due), hard))
    for position, amount in enumerate(unscheduled):
        moment = at_local(day, f"{8 + position // 2:02d}:{12 if position % 2 == 0 else 42}")
        add(moment, "cash", "unscheduled",
            cash("OPS-USD-1", "in" if amount > 0 else "out", str(abs(amount)),
                 f"MISC-{position + 1:02d}", "", unscheduled=True))
    return sorted(plan, key=lambda e: e.due_at)


def cash(account: str, direction: str, amount: str, reference: str, party: str,
         unscheduled: bool = False) -> dict:
    return {"account": account, "direction": direction, "amount": amount, "reference": reference,
            "party": party, "unscheduled": unscheduled}


def instruction(account: str, amount: str, reference: str, party: str, release_at: datetime,
                hard: bool) -> dict:
    return {"account": account, "currency": "USD", "amount": amount, "reference": reference,
            "counterparty": party, "release_at": release_at.isoformat(), "hard_deadline": hard}
