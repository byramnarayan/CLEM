"""
File:    app/api/v1/auth/schemas.py
Feature: Sign-in
Purpose: What each request must contain. FastAPI rejects anything else.
"""
from pydantic import BaseModel, Field

from app.api.schemas.requests import Text


class Login(BaseModel):
    username: str = Field(max_length=200)  # the email. A demo person has a short name instead
    password: str = Field(max_length=200)


class FirstPassword(BaseModel):
    link: str = Field(max_length=100)
    code: str = Field(max_length=10)
    password: str = Field(max_length=200)


class NewPerson(BaseModel):
    name: str = Field(max_length=80)
    email: str = Field(max_length=200)
    role: str = Field(max_length=30)
    reason: str = Text


class NewRole(BaseModel):
    role: str = Field(max_length=30)
    reason: str = Text


class Why(BaseModel):
    reason: str = Text
