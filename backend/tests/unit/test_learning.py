from app.api.v1.estimates.learning.services.features import case_features
from app.api.v1.estimates.learning.services.small_model import Example, mark, train_and_test


def _example(amount: float, critical: bool, rule: bool = False) -> Example:
    return Example(case_features("late_receipt", amount, amount, amount, rule, 60, []), rule, critical)


def test_model_learns_and_passes_its_test():
    data = [_example(amount, amount > 1e6) for _ in range(20) for amount in (1e4, 5e4, 5e6, 2e7)]
    params, metrics = train_and_test(data, None)
    assert metrics["passed"] and metrics["new"]["missed_critical"] == 0
    assert mark(params, _example(2e7, True).features, False) is True


def test_the_fixed_rule_is_a_floor():
    data = [_example(amount, amount > 1e6) for _ in range(20) for amount in (1e4, 5e4, 5e6, 2e7)]
    params, _ = train_and_test(data, None)
    assert mark(params, _example(1e4, False).features, True) is True


def test_a_model_that_is_not_better_is_rejected():
    data = [_example(1e4 * (1 + n % 7), n % 2 == 0, n % 2 == 0) for n in range(60)]
    _, metrics = train_and_test(data, None)
    assert metrics["passed"] is False
