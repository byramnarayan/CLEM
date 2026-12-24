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
            "ALD-10260": "15:36"}
QUEUE_TIMES = {"INT-2207": "14:45"}  # when the payment enters the release queue


def expected_events(day: date) -> list[dict]:
    rows = []
    for ref, account, party, direction, kind, amount, due, hard, charge in EXPECTED:
        rows.append({
            "reference": ref, "account": account, "currency": "USD", "counterparty": party,
            "direction": direction, "kind": kind, "amount": amount,
            "due_at": at_local(day, due).isoformat(), "hard_deadline": hard, "late_charge": charge})
    return rows


def planned_events(day: date, unscheduled: list[float]) -> list[SimEvent]:
    """Everything the simulated bank will do, in time order."""
    plan: list[SimEvent] = []

    def add(moment: datetime, kind: str, label: str, payload: dict) -> None:
        plan.append(SimEvent(due_at=moment, kind=kind, label=label, payload=payload, done=False))

    for ref, account, party, direction, _, amount, due, hard, _ in EXPECTED:
        if direction == "in":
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
