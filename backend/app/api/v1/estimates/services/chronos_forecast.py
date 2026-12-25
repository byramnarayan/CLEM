"""
File:    app/api/v1/estimates/services/chronos_forecast.py
Feature: Predict cash (3)
Purpose: Forecast from Amazon Chronos. Optional: run "uv sync --extra chronos" to use it.
Moved:   from app/estimates/flows/chronos.py. Only the imports changed.
"""
import importlib.util
import logging
import threading

from app.api.v1.estimates.services.covariates import WEEKDAY
from app.core.config import get_settings

log = logging.getLogger(__name__)
LONGEST_WITH_MARKS = 120  # past days, when Chronos also knows more about each day
Job = tuple[list[list[float]], list[float], list[dict] | None]


class ChronosForecaster:
    """Loads the model in the background, so CLEM starts at once and never waits for it."""

    def __init__(self) -> None:
        self._pipeline = None
        self._started = False
        self._lock = threading.Lock()
        self.problem: str | None = None

    @property
    def name(self) -> str:
        return get_settings().chronos_model.split("/")[-1]

    @property
    def ready(self) -> bool:
        return self._pipeline is not None

    def start(self) -> None:
        if get_settings().forecaster not in ("auto", "chronos"):
            self.problem = "Simple forecast, as chosen in the settings file"
            return
        with self._lock:
            if self._started:
                return
            self._started = True
        if importlib.util.find_spec("chronos") is None:
            self.problem = "Chronos is not installed"
            return
        threading.Thread(target=self.load, name="chronos-load", daemon=True).start()

    def load(self) -> None:
        try:
            from chronos import BaseChronosPipeline

            self._pipeline = BaseChronosPipeline.from_pretrained(
                get_settings().chronos_model, device_map="cpu")
            log.info("Chronos is ready")
        except Exception as error:  # any failure means we use the simple forecast
            self.problem = f"Chronos could not start: {type(error).__name__}"
            log.warning("%s: %s", self.problem, error)

    def forecast(self, days: list[list[float]], today: list[float], slots: int) -> list[dict]:
        import torch

        values = [value for day in days for value in day] + list(today)
        length = slots - len(today)
        quantiles, _ = self._pipeline.predict_quantiles(
            [torch.tensor(values, dtype=torch.float32)],
            prediction_length=length, quantile_levels=[0.1, 0.5, 0.9],
        )
        rows = quantiles[0].reshape(length, 3).tolist()
        return [{"low": a, "middle": b, "high": c} for a, b, c in rows]

    def forecast_many(self, jobs: list[Job], slots: int) -> list[list[dict]]:
        """Many days in one go. A job is the past days, the known part of today, and what is known about each of these
        days, today as the last one. That last part can be empty, for the forecast as it always was."""
        answers: list[list[dict]] = [[] for _ in jobs]
        for length in sorted({slots - len(today) for _, today, _ in jobs}):  # one call has one length
            places = [n for n, job in enumerate(jobs) if slots - len(job[1]) == length]
            quantiles, _ = self._pipeline.predict_quantiles(
                [_input(*jobs[n], length) for n in places], prediction_length=length,
                quantile_levels=[0.1, 0.5, 0.9])
            for n, found in zip(places, quantiles, strict=True):
                rows = found.reshape(length, 3).tolist()
                answers[n] = [{"low": a, "middle": b, "high": c} for a, b, c in rows]
        return answers


def _input(days: list[list[float]], today: list[float], marks: list[dict] | None, length: int) -> object:
    import numpy as np
    import torch

    if marks is not None:  # each series more makes Chronos slower, and people wait for the forecast
        days, marks = days[-LONGEST_WITH_MARKS:], marks[-LONGEST_WITH_MARKS - 1:]
    values = [value for day in days for value in day] + list(today)
    target = torch.tensor(values, dtype=torch.float32)
    if marks is None:
        return target
    lengths = [*(len(day) for day in days), len(today)]
    words = [_words(row) for row in marks]
    return {"target": target,
            "past_covariates": {name: np.array([row[name] for row, n in zip(words, lengths, strict=True)
                                                for _ in range(n)], dtype=str) for name in words[0]},
            "future_covariates": {name: np.array([words[-1][name]] * length, dtype=str) for name in words[0]}}


def _words(marks: dict) -> dict[str, str]:
    """Two words for a day: the weekday, and everything that is special about it."""
    special = [name for name, value in marks.items() if name != WEEKDAY and value]
    return {WEEKDAY: marks[WEEKDAY], "special": "+".join(special) or "no"}


chronos = ChronosForecaster()
