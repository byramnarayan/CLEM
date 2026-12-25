"""
File:    app/api/v1/simulator/service.py
Feature: Demo bank (12)
Purpose: The front door of this feature. Other parts of CLEM import from here, and the work is done in services/.
"""
from app.api.v1.simulator.services.day_plan import DEMO_DAYS
from app.api.v1.simulator.services.demo_buttons import (
    SCENARIOS,
    Scenario,
    bank_reply,
    break_feed,
    duplicate_credit,
    flexible_deadline,
    flexible_payment,
    low_borrowing,
    many_late,
    part_payment,
    play,
    receipt_lands,
    restore_feed,
    unusual_cash,
    wrong_amount,
)
from app.api.v1.simulator.services.practice_feedback import HOW_MANY, KINDS, add_practice_feedback
from app.api.v1.simulator.services.seed import DAY_TABLES, add_new_settings, seed_reference, start_day

__all__ = [
    "receipt_lands",
    "part_payment",
    "flexible_deadline",
    "break_feed",
    "restore_feed",
    "wrong_amount",
    "duplicate_credit",
    "many_late",
    "unusual_cash",
    "bank_reply",
    "low_borrowing",
    "flexible_payment",
    "play",
    "SCENARIOS",
    "DEMO_DAYS",
    "Scenario",
    "add_practice_feedback",
    "HOW_MANY",
    "KINDS",
    "seed_reference",
    "add_new_settings",
    "start_day",
    "DAY_TABLES",
]
