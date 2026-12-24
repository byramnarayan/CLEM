"""
File:    app/api/v1/estimates/services/arrival_stress.py
Feature: Predict cash (3)
Purpose: Notices a day when many receipts are late. On such a day, history is a poor guide.
Moved:   from app/estimates/arrival/stress.py. Only the imports changed.
"""
from math import sqrt

ENOUGH_RECEIPTS = 5
UNIFORM_SPREAD = 0.289  # standard deviation of a number picked evenly between 0 and 1
LIMIT = 1.645  # about a 5% false alarm rate


def many_are_late(today: list[tuple[list[int], float]]) -> bool:
    """
    today: for each receipt already due today, its bank's past delays and how late it is so far.
    On a normal day these sit evenly inside their own history, around the middle.
    """
    places = [sum(past <= delay for past in history) / len(history)
              for history, delay in today if history]
    if len(places) < ENOUGH_RECEIPTS:
        return False
    average = sum(places) / len(places)
    return average > 0.5 + LIMIT * UNIFORM_SPREAD / sqrt(len(places))
