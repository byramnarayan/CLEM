"""
File:    app/api/v1/estimates/learning/services/reviews.py
Feature: Learning (7)
Purpose: Training, approval and rollback. A model is never used until a person approves it.
Moved:   from app/estimates/learning/service.py. Only the imports changed.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.estimates.learning.services.small_model import Example, train_and_test
from app.core.clock import real_now
from app.core.config import get_settings
from app.core.errors import ClemError, Conflict, NotFound
from app.models import Feedback, FeedbackResult, ModelVersion, User


def examples(session: Session) -> list[Example]:
    """Feedback that later turned out to be wrong is left out."""
    rows = session.scalars(
        select(Feedback).outerjoin(FeedbackResult, FeedbackResult.feedback_id == Feedback.id)
        .where(Feedback.kind == "critical", FeedbackResult.supported.is_not(False))
        .order_by(Feedback.at, Feedback.id))
    return [Example(row.features, bool(row.context.get("rule_mark")), row.new_value == "critical")
            for row in rows]


def train(session: Session, user: User) -> ModelVersion:
    data = examples(session)
    needed = get_settings().learning_min_examples
    if len(data) < needed:
        raise ClemError(f"CLEM needs {needed} reviews to learn from. It has {len(data)}.", "too_few")
    active = session.scalar(select(ModelVersion).where(ModelVersion.status == "active"))
    params, metrics = train_and_test(data, active.params if active else None)
    if params is None:
        raise ClemError(metrics["reason"], "cannot_train")
    for old in session.scalars(select(ModelVersion).where(ModelVersion.status == "candidate")):
        old.status, old.note = "retired", "Replaced by a newer candidate."
    version = (session.scalar(select(func.max(ModelVersion.version))) or 0) + 1
    made = ModelVersion(version=version, params=params, metrics=metrics, trained_at=real_now(),
                        trained_by=user.name, note=metrics["reason"],
                        status="candidate" if metrics["passed"] else "rejected")
    session.add(made)
    session.flush()
    return made


def approve(session: Session, user: User, model_id: int) -> None:
    model = session.get(ModelVersion, model_id)
    if model is None:
        raise NotFound("This model")
    if model.status != "candidate":
        raise Conflict("Only a model that passed its test, and is waiting, can be approved.")
    _make_active(session, user, model, "Approved after it passed the test.")


def roll_back(session: Session, user: User) -> None:
    """Go back to the model used before, or to the fixed rule alone."""
    active = session.scalar(select(ModelVersion).where(ModelVersion.status == "active"))
    if active is None:
        raise Conflict("No learned model is in use.")
    earlier = session.scalar(
        select(ModelVersion).where(ModelVersion.status == "retired", ModelVersion.version < active.version,
                                   ModelVersion.decided_at.is_not(None))
        .order_by(ModelVersion.version.desc()).limit(1))
    active.status, active.note = "rolled_back", f"Switched off by {user.name}."
    if earlier:
        _make_active(session, user, earlier, f"Brought back by {user.name}.")


def _make_active(session: Session, user: User, model: ModelVersion, note: str) -> None:
    for old in session.scalars(select(ModelVersion).where(ModelVersion.status == "active")):
        old.status = "retired"
    model.status, model.note = "active", note
    model.decided_by, model.decided_at = user.name, real_now()
