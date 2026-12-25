"""
File:    app/api/v1/cases/services/approved_total.py
Feature: Case handling (5)
Purpose: How much cash one person approved today. The limit of a checker is for the whole day.
"""
from decimal import Decimal

from app.api.v1.decision.services.cost_calculator import FUNDING
from app.models import User
from app.worker.day import Day

MOVES_CASH = (*FUNDING, "release")


def approved_so_far(day: Day, user: User) -> Decimal:
    return sum((p.amount for p in day.approved_today(user.id) if p.option in MOVES_CASH), Decimal(0))
