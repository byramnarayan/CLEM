"""
File:    app/api/v1/proof/schemas.py
Feature: Proof (9)
Purpose: Request bodies for this feature.
"""
from typing import Annotated

from pydantic import BaseModel, Field

from app.api.schemas.requests import Text


class PayDaysSet(BaseModel):
    days: list[Annotated[int, Field(ge=1, le=31)]] = Field(max_length=10)


class CovariateAsk(BaseModel):
    turn_on: bool
    reason: str = Text
