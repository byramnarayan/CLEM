"""
File:    app/api/v1/estimates/learning/services/small_model.py
Feature: Learning (7)
Purpose: A small logistic model for "would a person call this critical?". Stored as plain numbers.
Moved:   from app/estimates/learning/model.py. Only the imports changed.
"""
from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import LogisticRegression

from app.api.v1.estimates.learning.services.features import LABELS, NAMES, as_row

THRESHOLD = 0.5
TEST_SHARE = 0.3


@dataclass(frozen=True)
class Example:
    features: dict
    rule_mark: bool  # what the fixed rule said
    person_mark: bool  # what the person said


def fit(examples: list[Example]) -> dict:
    x = np.array([as_row(e.features) for e in examples])
    y = np.array([e.person_mark for e in examples], dtype=int)
    centre, spread = x.mean(0), x.std(0)
    spread[spread == 0] = 1.0
    model = LogisticRegression(alpha=1.0, max_iter=1000).fit((x - centre) / spread, y)
    return {
        "names": list(NAMES),
        "centre": centre.round(6).tolist(),
        "spread": spread.round(6).tolist(),
        "weights": model.coef_[0].round(6).tolist(),
        "start": round(float(model.intercept_[0]), 6),
    }


def probability(params: dict, features: dict) -> float:
    row = np.array([float(features.get(name, 0.0)) for name in params["names"]])
    scaled = (row - np.array(params["centre"])) / np.array(params["spread"])
    return float(1 / (1 + np.exp(-(params["start"] + scaled @ np.array(params["weights"])))))


def mark(params: dict | None, example_features: dict, rule_mark: bool) -> bool:
    """The model can raise a mark. It can never lower one that the fixed rule has set."""
    if rule_mark or params is None:
        return rule_mark
    return probability(params, example_features) >= THRESHOLD


def why(params: dict, features: dict) -> list[str]:
    """The two facts that pushed this case up the most."""
    row = (np.array(as_row(features)) - np.array(params["centre"])) / np.array(params["spread"])
    push = row * np.array(params["weights"])
    return [LABELS[params["names"][i]] for i in np.argsort(-push)[:2] if push[i] > 0]


def measure(params: dict | None, tests: list[Example]) -> dict:
    marks = [mark(params, e.features, e.rule_mark) for e in tests]
    return {
        "missed_critical": sum(e.person_mark and not m for e, m in zip(tests, marks, strict=True)),
        "corrections": sum(e.person_mark != m for e, m in zip(tests, marks, strict=True)),
    }


def train_and_test(examples: list[Example], current: dict | None) -> tuple[dict | None, dict]:
    """
    Train on the older feedback and test on the newest, which the model has not seen.
    The new model passes only if it misses no more critical cases and needs fewer corrections.
    """
    cut = round(len(examples) * (1 - TEST_SHARE))
    train, tests = examples[:cut], examples[cut:]
    if len({e.person_mark for e in train}) < 2:
        return None, {"passed": False, "reason": "All the feedback says the same thing."}
    params = fit(train)
    old, new = measure(current, tests), measure(params, tests)
    passed = (new["missed_critical"] <= old["missed_critical"]
              and new["corrections"] < old["corrections"])
    return params, {"trained_on": len(train), "tested_on": len(tests), "old": old, "new": new,
                    "passed": passed,
                    "reason": "Fewer corrections, and no more critical cases missed." if passed
                    else "It is not better than the marks we use now."}
