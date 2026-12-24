"""
File:    app/api/v1/facts/schemas.py
Feature: Read bank data and match feeds (1, 2)
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from pydantic import BaseModel, Field


class BankFile(BaseModel):
    format: str = Field(max_length=20)
    source: str = Field(min_length=2, max_length=40)
    text: str = Field(max_length=2_000_000)
