"""
File:    app/api/v1/value/service.py
Feature: Value (8)
Purpose: The front door of this feature. Other parts of CLEM import from here, and the work is done
         in services/.
"""
from app.api.v1.value.services.value_report import value_today

__all__ = ["value_today"]
