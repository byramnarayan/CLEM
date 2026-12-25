"""
File:    app/api/v1/cases/services/settings_actions.py
Feature: Case handling (5)
Purpose: Change a cost or limit. One person asks and another person approves.
Moved:   from app/cases/actions/settings.py. Only the imports changed.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.roles import need
from app.core.clock import real_now
from app.core.errors import ClemError, Conflict, NotAllowed
from app.core.settings_store import CATALOGUE, current_settings
from app.models import Setting, SettingChange, User


def ask_change(session: Session, user: User, key: str, value: Decimal, reason: str) -> SettingChange:
    need(user, "change_setting")
    info = CATALOGUE.get(key)
    if info is None:
        raise ClemError("This setting does not exist.", "bad_setting")
    if not info.low <= value <= info.high:
        raise ClemError(f"{info.label} must be between {info.low:,} and {info.high:,}.", "out_of_range")
    if info.unit == "time" and value % 1 * 100 >= 60:
        raise ClemError("Write the time as hours and minutes, for example 17.30.", "out_of_range")
    waiting = select(SettingChange.id).where(SettingChange.key == key, SettingChange.status == "pending")
    if session.scalar(waiting):
        raise Conflict("A change to this setting is already waiting for approval.")
    row = current_settings(session).get(key)
    change = SettingChange(key=key, old_value=row.value if row else None, new_value=value,
                           reason=need_reason(reason), status="pending", proposed_by_id=user.id,
                           proposed_at=real_now())
    session.add(change)
    session.flush()
    return change


def answer_change(session: Session, user: User, change_id: int, approve: bool, asked_by: str) -> None:
    need(user, "change_setting")
    change = session.get(SettingChange, change_id)
    if change is None or change.status != "pending":
        raise Conflict("This change was already answered.")
    if change.proposed_by_id == user.id:
        raise NotAllowed("You asked for this change, so another person must approve it.")
    change.status = "approved" if approve else "rejected"
    change.decided_by_id, change.decided_at = user.id, real_now()
    if approve:
        last = current_settings(session).get(change.key)
        session.add(Setting(key=change.key, version=last.version + 1 if last else 1,
                            value=change.new_value, set_by=asked_by, approved_by=user.name,
                            valid_from=real_now()))
    session.flush()
