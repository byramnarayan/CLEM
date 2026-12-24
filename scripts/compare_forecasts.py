"""Compares Chronos with the simple forecast on made-up days that neither has seen.

Run it from the backend folder:  python ../scripts/compare_forecasts.py
Lower is better. The Proof screen runs the same test and saves the result.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.api.v1.estimates.services.chronos_forecast import chronos  # noqa: E402
from app.api.v1.proof.services.forecast_test import compare, simple  # noqa: E402

chronos.load()
forecasts = simple() | ({chronos.name: chronos.forecast} if chronos.ready else {})
result = compare(forecasts)
for model in result["models"]:
    print(f"{model['name']:22s} average score {model['score']:6d}   inside its range {model['inside_range']:.0%}")
if not chronos.ready:
    print(f"Chronos was not tested: {chronos.problem}")
