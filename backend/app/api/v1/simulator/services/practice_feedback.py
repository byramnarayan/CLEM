"""
File:    app/api/v1/simulator/services/practice_feedback.py
Feature: Demo bank (12)
Purpose: Made-up reviews, so the learning screen can be shown before real reviews exist. They are
         marked as synthetic everywhere. The hidden pattern: people call a case critical when the
         amount is large, and time is short or the bank is often late, even without a fixed
         deadline. The fixed rule misses this.
Moved:   from app/simulator/practice_feedback.py. Only the imports changed.
"""
from datetime import timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.estimates.learning.services.features import case_features
from app.core.clock import real_now
from app.core.errors import Conflict
from app.models import Feedback

HOW_MANY = 120
KINDS = ("late_receipt", "late_receipt", "late_receipt", "unusual_cash", "duplicate", "wrong_amount")


def add_practice_feedback(session: Session) -> int:
    if session.scalar(select(func.count(Feedback.id)).where(Feedback.source == "synthetic")):
        raise Conflict("The practice reviews are already loaded.")
    random = np.random.default_rng(23)
    start = real_now() - timedelta(days=60)
    for number in range(HOW_MANY):
        kind = KINDS[int(random.integers(len(KINDS)))]
        amount = float(10 ** random.uniform(4.5, 7.8))
        hard = bool(random.random() < 0.25)
        left = float(random.uniform(10, 480))
        short = amount if random.random() < 0.6 else 0.0
        rule = hard and short > 0
        delays = [int(d) for d in random.lognormal(np.log(random.uniform(5, 60)), 0.9, 30)]
        often_late = sum(d > 60 for d in delays) / len(delays) > 0.2
        matters = rule or amount > 15_000_000 or (amount > 2_000_000 and (left < 200 or often_late))
        person = matters if random.random() > 0.04 else not matters
        words = {True: "critical", False: "not critical"}
        session.add(Feedback(
            kind="critical", case_ref=f"Practice case {number + 1}", case_key=f"practice:{number + 1}",
            old_value=words[rule], new_value=words[person], reason_code="other",
            reason_text="Made-up review for practice", user_id=None, user_name="Practice data",
            at=start + timedelta(hours=11 * number), source="synthetic",
            features=case_features(kind, amount, amount * 1.3, short, hard, left, delays),
            context={"type": kind, "rule_mark": rule}))
    session.flush()
    return HOW_MANY
