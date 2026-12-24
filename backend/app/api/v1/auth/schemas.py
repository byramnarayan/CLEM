"""
File:    app/api/v1/auth/schemas.py
Feature: Sign-in
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from pydantic import BaseModel, Field


class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)
