"""
File:    app/api/v1/cases/schemas.py
Feature: Case handling (5)
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from pydantic import BaseModel, Field

from app.api.schemas.requests import Answer, Text


class Note(BaseModel):
    note: str = Text


class Dismiss(BaseModel):
    reason_code: str = Field(max_length=40)
    reason: str = Text


class OpeningAnswer(BaseModel):
    answer: str = Field(pattern="^(yes|no|not_sure)$")


class SamePayout(BaseModel):
    same: bool
    reason: str = Text


class DifferenceAnswer(BaseModel):
    answer: str = Field(pattern="^(bank|clem)$")
    reason: str = Text


class Propose(BaseModel):
    card_version: int
    plan_version: int | None = None  # needed while one plan for each account decides
    option: str = Field(max_length=30)
    reason: str = Text


class ProposalAnswer(Answer):
    card_version: int  # the card on the screen of the person who answers
    plan_version: int | None = None


class LenderAnswer(BaseModel):
    paid: bool
    reason: str = Text
    contact: str = Field(max_length=80)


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
