"""What each request must contain. FastAPI rejects anything else."""
from decimal import Decimal

from pydantic import BaseModel, Field

Text = Field(default="", max_length=1000)


class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


class Answer(BaseModel):
    approve: bool
    reason: str = Text


class SettingAsk(BaseModel):
    key: str = Field(max_length=60)
    value: Decimal
    reason: str = Text


class BankFile(BaseModel):
    format: str = Field(max_length=20)
    source: str = Field(min_length=2, max_length=40)
    text: str = Field(max_length=2_000_000)
