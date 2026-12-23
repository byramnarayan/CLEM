"""What each request must contain. FastAPI rejects anything else."""
from decimal import Decimal

from pydantic import BaseModel, Field

Text = Field(default="", max_length=1000)


class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


class Note(BaseModel):
    note: str = Text


class Dismiss(BaseModel):
    reason_code: str = Field(max_length=40)
    reason: str = Text


class Propose(BaseModel):
    card_version: int
    option: str = Field(max_length=30)
    reason: str = Text


class Answer(BaseModel):
    approve: bool
    reason: str = Text


class MarkReview(BaseModel):
    critical: bool
    reason_code: str = Field(max_length=40)
    reason: str = Text


class Opinion(BaseModel):
    about: str = Field(pattern="^(advice|explanation)$")
    useful: bool
    reason: str = Text


class WhatIf(BaseModel):
    chance_not_arriving: float | None = Field(default=None, ge=0, le=1)
    cost_of_failing: float | None = Field(default=None, ge=0, le=1e9)
    borrowing_rate: float | None = Field(default=None, ge=0, le=100)


class SettingAsk(BaseModel):
    key: str = Field(max_length=60)
    value: Decimal
    reason: str = Text


class Jump(BaseModel):
    to: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    minutes: int | None = Field(default=None, ge=1, le=240)


class Run(BaseModel):
    running: bool
    speed: int = Field(default=1, ge=1, le=60)


class BankFile(BaseModel):
    format: str = Field(max_length=20)
    source: str = Field(min_length=2, max_length=40)
    text: str = Field(max_length=2_000_000)
