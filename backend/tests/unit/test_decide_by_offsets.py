"""The same moment written with two time offsets is not a change of advice."""
from app.api.v1.decision.services.cards import same_advice

CARD = {"advice": "hold", "option": "release", "amount": "100", "options": []}


def test_same_moment_with_two_offsets_is_the_same_advice():
    first = {**CARD, "decide_by": "2026-12-24T10:30:00+00:00"}
    second = {**CARD, "decide_by": "2026-12-24T16:00:00+05:30"}
    assert same_advice(first, second)


def test_a_different_moment_is_a_change():
    first = {**CARD, "decide_by": "2026-12-24T10:30:00+00:00"}
    second = {**CARD, "decide_by": "2026-12-24T10:45:00+00:00"}
    assert not same_advice(first, second)
