"""
File:    app/api/v1/settings/routes.py
Feature: Settings
Moved:   from app/api/routes/settings.py. Only the imports changed.
"""
from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_reference
from app.api.schemas.requests import Answer
from app.api.v1.cases.services.case_rows import person
from app.api.v1.cases.services.roles import need
from app.api.v1.cases.services.settings_actions import answer_change, ask_change
from app.api.v1.facts.services.readers.file_upload import load_reference, screen_row
from app.api.v1.settings.schemas import PastDays, ReferenceAnswer, ReferenceRow, SettingAsk
from app.api.v1.settings.services.clean_history import clean
from app.api.v1.settings.services.reference_changes import answer_changes, list_reference
from app.core.database import read_together
from app.core.errors import ClemError
from app.core.settings_store import CATALOGUE, current_settings
from app.models import SettingChange
from app.worker.engine import change_and_update, change_now, changing
from app.worker.pipeline import Pipeline

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
def settings(user: CurrentUser) -> dict:
    rows, changes = read_together(
        current_settings,
        lambda s: list(s.scalars(select(SettingChange).order_by(SettingChange.id.desc()).limit(30))))
    users = get_reference().users

    def number(value):
        return None if value is None else float(value)

    return {
        "settings": [{
            "key": s.key, "label": s.label, "unit": s.unit, "help": s.help, "low": float(s.low), "high": float(s.high),
            "value": number(rows[s.key].value) if s.key in rows else None,
            "version": rows[s.key].version if s.key in rows else 0,
            "set_by": rows[s.key].set_by if s.key in rows else None,
            "approved_by": rows[s.key].approved_by if s.key in rows else None,
        } for s in CATALOGUE.values()],
        "changes": [{
            "id": c.id, "key": c.key, "label": CATALOGUE[c.key].label, "old": number(c.old_value),
            "new": number(c.new_value), "reason": c.reason, "status": c.status,
            "asked_by": person(users[c.proposed_by_id]), "asked_at": c.proposed_at,
            "answered_by": person(users.get(c.decided_by_id))} for c in changes],
    }


@router.post("/changes")
def ask(body: SettingAsk, user: CurrentUser) -> dict:
    with changing() as session:
        return {"id": ask_change(session, user, body.key, body.value, body.reason).id}


@router.post("/changes/{change_id}/answer")
def answer(change_id: int, body: Answer, user: CurrentUser) -> dict:
    def save(session: Session) -> None:
        change = session.get(SettingChange, change_id)
        asked_by = get_reference().users[change.proposed_by_id].name if change else ""
        answer_change(session, user, change_id, body.approve, asked_by)

    change_and_update(save)  # new costs change the cards at once
    return {"ok": True}


# --- banks and accounts ---


@router.get("/reference")
def reference(user: CurrentUser) -> dict:
    """Every account, bank and alias: what CLEM uses, what waits for a second person, and the earlier versions."""
    return read_together(lambda session: list_reference(session, user))[0]


@router.post("/reference")
def add_reference(body: ReferenceRow, user: CurrentUser) -> dict:
    """One new or changed record from the screen, with the same checks as a file."""
    need(user, "load_files")
    answer = load_reference(body.kind, screen_row(body.kind, body.values), "1,234.56", user)
    if not answer["saved"]:
        error = ClemError("Correct the marked fields.", "bad_row")
        error.details = {"problems": answer["problems"]}
        raise error
    return answer


@router.post("/reference/answer")
def answer_reference(body: ReferenceAnswer, user: CurrentUser) -> dict:
    def save(pipeline: Pipeline) -> int:
        count = answer_changes(pipeline.session, user, body.ids, body.approve, body.reason)
        pipeline.day.add([])  # a changed payment can have another place in the order
        pipeline.day.reference_changed()  # a new account or name can change today's cash at once
        return count

    return {"answered": change_now(save)}


@router.post("/payouts/{payout_id}/clean")
def clean_past(payout_id: int, body: PastDays, user: CurrentUser) -> dict:
    """These past entries were this payout. It is planned now, so the forecast leaves them out."""
    def save(pipeline: Pipeline) -> int:
        count = clean(pipeline.session, user, payout_id, body.days)
        pipeline.day.forecasts.clear()  # a new one is made in this step
        pipeline.day.reference_changed()
        return count

    return {"cleaned": change_now(save)}
