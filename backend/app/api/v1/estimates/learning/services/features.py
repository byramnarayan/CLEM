"""
File:    app/api/v1/estimates/learning/services/features.py
Feature: Learning (7)
Purpose: The few facts about a case that the learning model looks at.
Moved:   from app/estimates/learning/features.py. Only the imports changed.
"""
from math import log10

NAMES = ("amount_size", "short_share", "hard_deadline", "time_pressure", "bank_often_late",
         "feed_silent", "is_duplicate", "is_wrong_amount", "is_unusual_cash")

LABELS = {
    "amount_size": "Size of the amount",
    "short_share": "How much of the payment is short",
    "hard_deadline": "Payment has a fixed deadline",
    "time_pressure": "Little time left",
    "bank_often_late": "This bank is often late",
    "feed_silent": "A feed is silent",
    "is_duplicate": "Possible duplicate",
    "is_wrong_amount": "Amount does not match",
    "is_unusual_cash": "Unusual cash",
}


def case_features(case_type: str, amount: float, payment_amount: float, shortfall: float,
                  hard_deadline: bool, minutes_left: float | None, delays: list[int]) -> dict:
    often = sum(d > 60 for d in delays) / len(delays) if delays else 0.0
    pressure = 0.0 if minutes_left is None else 1 - min(max(minutes_left, 0), 480) / 480
    return {
        "amount_size": round(log10(max(amount, 1)) / 10, 4),
        "short_share": round(min(shortfall / payment_amount, 1.0), 4) if payment_amount else 0.0,
        "hard_deadline": float(hard_deadline),
        "time_pressure": round(pressure, 4),
        "bank_often_late": round(often, 4),
        "feed_silent": float(case_type == "feed_silent"),
        "is_duplicate": float(case_type == "duplicate"),
        "is_wrong_amount": float(case_type == "wrong_amount"),
        "is_unusual_cash": float(case_type in ("unusual_cash", "overpayment")),
    }


def as_row(features: dict) -> list[float]:
    return [float(features.get(name, 0.0)) for name in NAMES]
