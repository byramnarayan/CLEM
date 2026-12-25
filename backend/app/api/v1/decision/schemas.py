"""
File:    app/api/v1/decision/schemas.py
Feature: Decision card (4)
Purpose: What each request must contain. FastAPI rejects anything else. The web addresses of the card itself are in the
         cases feature.
"""
from typing import Annotated

from pydantic import BaseModel, Field

References = Annotated[list[Annotated[str, Field(max_length=60)]], Field(max_length=50)]


class Trial(BaseModel):
    arrives: References = []
    missing: References = []
