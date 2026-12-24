"""
File:    app/api/v1/settings/schemas.py
Feature: Settings
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from decimal import Decimal

from pydantic import BaseModel, Field

from app.api.schemas.requests import Text


class SettingAsk(BaseModel):
    key: str = Field(max_length=60)
    value: Decimal
    reason: str = Text
