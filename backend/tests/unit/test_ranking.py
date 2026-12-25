"""The 20 mornings: the same rules as the real plan, and wrong answers stay visible."""
from app.api.v1.proof.services.ranking_cases import MORNINGS, Account, Late
from app.api.v1.proof.services.ranking_test import ranking_test, real_loss


def test_every_morning_is_counted_and_misses_are_shown():
    answer = ranking_test()
    assert answer["total"] == len(MORNINGS) == len(answer["cases"]) == 20
    for method, right in answer["right"].items():
        assert right == sum(c["right"][method] for c in answer["cases"])
    assert 0 < answer["right"]["clem"] < 20  # a perfect result on our own cases would be a reason to look again
    assert answer["right"]["clem"] > max(answer["right"]["largest"], answer["right"]["oldest"])


def test_the_real_loss_is_worked_out_from_what_came():
    late = Late(5, 30, (20, 10), False)
    assert real_loss(Account("A", 10, (late,), None)) == 0
    assert real_loss(Account("A", 10, (late,), 10)) == 0
    assert real_loss(Account("A", 7, (late,), 10)) == 25_833.33  # 25,000 + 3M x 10% / 360
    assert real_loss(Account("A", 7, (late,), 10, fixed=False)) == 500
