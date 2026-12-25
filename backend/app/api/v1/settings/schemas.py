"""
File:    app/api/v1/settings/schemas.py
Feature: Settings
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.api.schemas.requests import Text


class ReferenceRow(BaseModel):
    kind: Literal["accounts", "banks", "aliases"]
    values: dict[str, Annotated[str, Field(max_length=200)]] = Field(max_length=20)


class ReferenceAnswer(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=5000)
    approve: bool
    reason: str = Text


class SettingAsk(BaseModel):
    key: str = Field(max_length=60)
    value: Decimal
    reason: str = Text
