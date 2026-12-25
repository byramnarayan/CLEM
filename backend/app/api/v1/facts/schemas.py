"""
File:    app/api/v1/facts/schemas.py
Feature: Read bank data and match feeds (1, 2)
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class BankFile(BaseModel):
    format: str = Field(max_length=20)
    source: str = Field(min_length=2, max_length=40)
    text: str = Field(max_length=2_000_000)


class EntryAnswer(BaseModel):
    answer: Literal["ignore", "count", "date", "not_sure"]
    reason: str = Field(default="", max_length=1000)
    version: int
    booking_date: date | None = None


class StatementAnswer(BaseModel):
    reason: str = Field(default="", max_length=1000)


class EntryFilters(BaseModel):
    search: str = Field(default="", max_length=80)
    account: str = Field(default="", max_length=40)
    state: Literal["all", "counted", "under_review", "needs_answer", "held", "reversed", "copies",
                   "not_counted"] = "all"
    direction: Literal["", "in", "out"] = ""
    min_amount: Decimal | None = Field(default=None, ge=0, max_digits=20)
    max_amount: Decimal | None = Field(default=None, ge=0, max_digits=20)
    sort: Literal["-time", "time", "-amount", "amount"] = "-time"
    page: int = Field(default=1, ge=1, le=100_000)
    page_size: int = Field(default=50, ge=1, le=200)
