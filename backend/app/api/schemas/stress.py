"""What a stress test request must contain."""
from datetime import date

from pydantic import BaseModel, Field

from app.stress.calculate.problems import Problems, read_problems


class ProblemChoice(BaseModel):
    late_receipts: list[str] = Field(default=[], max_length=500)
    less_cash: float = 0  # the range is checked with the other rules, so the message is in plain words
    feeds_down: list[str] = Field(default=[], max_length=50)

    def read(self) -> Problems:
        return read_problems(self.late_receipts, self.less_cash, self.feeds_down)


class ScenarioSave(BaseModel):
    name: str = Field(max_length=80)
    reason: str = Field(max_length=400)
    review_on: date
    problems: ProblemChoice


class ScenarioChange(ScenarioSave):
    seen_version: int
