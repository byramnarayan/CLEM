"""
File:    app/api/v1/simulator/schemas.py
Feature: Demo bank (12)
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from typing import Literal

from pydantic import BaseModel, Field


class Jump(BaseModel):
    to: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    minutes: int | None = Field(default=None, ge=1, le=240)


class Reset(BaseModel):
    day: Literal["usual", "two_late"] = "usual"


class Run(BaseModel):
    running: bool
    speed: int = Field(default=1, ge=1, le=60)
