"""
File:    app/api/v1/estimates/learning/routes.py
Feature: Learning (7)
Moved:   from app/api/routes/learning.py. Only the imports changed.
"""
from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import CurrentUser, get_reference
from app.api.schemas.requests import Answer
from app.api.v1.cases.services.roles import need
from app.api.v1.estimates.learning.services import reviews as service
from app.api.v1.estimates.learning.services.features import LABELS
from app.api.v1.estimates.learning.services.limit_suggestions import answer_suggestion
from app.api.v1.simulator.services.practice_feedback import add_practice_feedback
from app.core.config import get_settings
from app.core.database import read_together
from app.models import Feedback, FeedbackResult, LimitSuggestion, ModelVersion
from app.worker.engine import changing, move_clock

router = APIRouter(prefix="/learning", tags=["Learning"])


@router.get("")
def overview(user: CurrentUser) -> dict:
    recent, usable, by_people, models, limits, results = read_together(
        lambda s: list(s.scalars(select(Feedback).where(Feedback.source == "person")
                                 .order_by(Feedback.id.desc()).limit(50))),
        lambda s: len(service.examples(s)),
        lambda s: s.scalar(select(func.count(Feedback.id)).where(Feedback.source == "person")),
        lambda s: list(s.scalars(select(ModelVersion).order_by(ModelVersion.version.desc()))),
        lambda s: list(s.scalars(select(LimitSuggestion).order_by(LimitSuggestion.id.desc()).limit(20))),
        lambda s: {r.feedback_id: r for r in s.scalars(select(FeedbackResult))},
    )
    parties = get_reference().parties
    return {
        "usable_reviews": usable,
        "reviews_needed": get_settings().learning_min_examples,
        "reviews_by_people": by_people,
        "models": [_model(m) for m in models],
        "limits": [{"id": s.id, "party": parties[s.counterparty_id].name, "old": s.old_minutes, "new": s.new_minutes,
                    "evidence": s.evidence, "status": s.status, "decided_by": s.decided_by} for s in limits],
        "feedback": [{
            "id": f.id, "kind": f.kind, "case": f.case_ref, "old": f.old_value, "new": f.new_value,
            "reason": f.reason_text, "by": f.user_name, "at": f.at,
            "result": results[f.id].note if f.id in results else None} for f in recent],
    }


def _model(model: ModelVersion) -> dict:
    pushes = sorted(zip(model.params["names"], model.params["weights"], strict=True), key=lambda p: -abs(p[1]))
    return {"id": model.id, "version": model.version, "status": model.status, "metrics": model.metrics,
            "note": model.note, "trained_at": model.trained_at, "trained_by": model.trained_by,
            "decided_by": model.decided_by, "weights": [{"label": LABELS[n], "weight": w} for n, w in pushes]}


@router.post("/practice")
def practice(user: CurrentUser) -> dict:
    need(user, "manage_learning")
    with changing() as session:
        return {"added": add_practice_feedback(session)}


@router.post("/train")
def train(user: CurrentUser) -> dict:
    need(user, "manage_learning")
    with changing() as session:
        return _model(service.train(session, user))


@router.post("/models/{model_id}/approve")
def approve(model_id: int, user: CurrentUser) -> dict:
    need(user, "manage_learning")
    with changing() as session:
        service.approve(session, user, model_id)
    move_clock()
    return {"ok": True}


@router.post("/rollback")
def rollback(user: CurrentUser) -> dict:
    need(user, "manage_learning")
    with changing() as session:
        service.roll_back(session, user)
    move_clock()
    return {"ok": True}


@router.post("/limits/{suggestion_id}/answer")
def answer_limit(suggestion_id: int, body: Answer, user: CurrentUser) -> dict:
    need(user, "change_limit")
    with changing() as session:
        answer_suggestion(session, user, suggestion_id, body.approve)
    return {"ok": True}
