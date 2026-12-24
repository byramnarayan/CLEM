"""What each request must contain. FastAPI rejects anything else."""

from pydantic import BaseModel, Field

Text = Field(default="", max_length=1000)


class Answer(BaseModel):
    approve: bool
    reason: str = Text
