"""
File:    app/api/v1/simulator/services/bank_data.py
Feature: Demo bank (12)
Purpose: Made-up accounts, banks and history. No real bank or person is used.
Moved:   from app/simulator/bank_data.py. Only the imports changed.
"""
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

FEEDS = [
    # code, name, limit in minutes
    ("MERIDIAN", "Meridian Bank intraday reports", 15),
    ("HARBOR", "Harbor Trust intraday reports", 15),
    ("NORTHGATE", "Northgate Custody reports", 20),
]

ACCOUNTS = [
    # code, name, correspondent, opening balance, has unscheduled cash, feed
    ("NOSTRO-USD-1", "USD Nostro", "Meridian Bank", "4200000", False, "MERIDIAN"),
    ("OPS-USD-1", "USD Operations", "Harbor Trust", "2600000", True, "HARBOR"),
    ("CUSTODY-USD-1", "USD Custody", "Northgate Custody", "11000000", False, "NORTHGATE"),
]


@dataclass(frozen=True)
class Party:
    name: str
    group: str
    agent: str
    tolerance: int
    typical_delay: float
    cases: int = 60


PARTIES = [
    Party("Kestrel Bank", "large banks", "Atlas Clearing", 15, 0),  # history is fixed below
    Party("Aldgate Bank", "large banks", "Atlas Clearing", 15, 10),
    Party("Fenwick Trust", "large banks", "Borealis Clearing", 15, 14),
    Party("Juniper Bank", "regional banks", "Atlas Clearing", 15, 18),
    Party("Marlow Savings", "regional banks", "Atlas Clearing", 20, 20),
    Party("Oakhurst Bank", "regional banks", "Borealis Clearing", 20, 16),
    Party("Orchid Bank", "regional banks", "Atlas Clearing", 15, 15, cases=4),
    Party("Continental Clearing", "clearing houses", "Continental Clearing", 5, 3),
    Party("Lender Group Agent", "agents", "Borealis Clearing", 15, 8),
    Party("Summit Exchange", "clearing houses", "Continental Clearing", 5, 3),
    Party("Our bank", "own accounts", "Our bank", 5, 2),
]

# 60 past Kestrel receipts. At 30 minutes late, 20 were still missing and 14 of them took more than
# 90 minutes. At 60 minutes late, 17 were still missing. This is the worked example in the design.
KESTREL_DELAYS = [d % 27 for d in range(40)] + [36, 44, 52] + [67, 74, 83] + [
    105, 118, 126, 140, 155, 170, 188, 205, 230, 255, 290, 320, 360, 410]


def past_delays(party: Party, random: np.random.Generator) -> list[int]:
    if party.name == "Kestrel Bank":
        return [int(d) for d in random.permutation(KESTREL_DELAYS)]
    values = random.lognormal(np.log(party.typical_delay), 0.8, party.cases)
    return [int(v) for v in values]


def past_unscheduled(day: date, random: np.random.Generator, days: int = 60) -> list[tuple[date, list]]:
    """Net unscheduled cash for each half hour, on past working days."""
    hours = np.arange(20)
    shape = 35_000 * np.sin((hours - 4) / 20 * 2 * np.pi)
    rows, current = [], day
    while len(rows) < days:
        current -= timedelta(days=1)
        if current.weekday() >= 5:
            continue
        scale = 1.25 if current.weekday() == 4 else 1.0
        values = shape * scale + random.normal(0, 22_000, 20)
        rows.append((current, [round(float(v), 2) for v in values]))
    return rows[::-1]


def today_unscheduled(random: np.random.Generator) -> list[float]:
    hours = np.arange(20)
    shape = 35_000 * np.sin((hours - 4) / 20 * 2 * np.pi)
    return [round(float(v), 2) for v in shape + random.normal(0, 18_000, 20)]
