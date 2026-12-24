"""
File:    app/api/v1/estimates/services/forecast_baseline.py
Feature: Predict cash (3)
Purpose: Simple forecast of unscheduled cash: past days at this time, adjusted for how today is
         going.
Moved:   from app/estimates/flows/baseline.py. Only the imports changed.
"""
import numpy as np

NAME = "time-of-day average"
RECENT_DAYS = 20


def forecast(days: list[list[float]], today: list[float], slots: int) -> list[dict]:
    history = np.array(days[-RECENT_DAYS:], dtype=float)
    done = len(today)
    future = history[:, done:slots]
    if done >= 4:
        usual = np.median(history[:, :done].sum(axis=1))
        # Only scale when past totals are clearly on one side of zero.
        if abs(usual) > history[:, :done].sum(axis=1).std():
            future = future * float(np.clip(sum(today) / usual, 0.5, 2.0))
    low, middle, high = np.quantile(future, [0.1, 0.5, 0.9], axis=0)
    return [{"low": float(a), "middle": float(b), "high": float(c)}
            for a, b, c in zip(low, middle, high, strict=True)]
