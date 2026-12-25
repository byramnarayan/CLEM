"""
File:    app/api/v1/auth/services/people.py
Feature: Sign-in
Purpose: Who may use CLEM. The Admin asks, and another person approves. Only a block works at once. Nobody is deleted,
         because their name stands in the history.
"""
import re
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth.services.links import new_link, open_link
from app.api.v1.cases.services.common import need_reason
from app.api.v1.cases.services.history import SYSTEM, record
from app.api.v1.cases.services.lifecycle import OWNER_ROLE
from app.api.v1.cases.services.roles import ROLE_NAMES, may, need
from app.core.clock import real_now
from app.core.errors import ClemError, Conflict, NotAllowed, NotFound
from app.models import Case, SignInEvent, User, UserChange
from app.worker.day import Day

EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
NEVER_EMPTY = ("admin", "senior")  # without one of these, nobody could let a new person in
WORDS = {"add": "is new", "role": "gets another role", "unblock": "may sign in again", "link": "gets a new link"}


def _person(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFound("This person")
    if user.email is None:
        raise NotAllowed("This is a demo person. Demo people never change.")
    return user


def _ask(session: Session, admin: User, user: User, kind: str, old: dict | None, new: dict | None,
         reason: str) -> UserChange:
    if session.scalar(select(UserChange.id).where(UserChange.user_id == user.id, UserChange.status == "pending")):
        raise Conflict(f"Something about {user.name} already waits for approval.")
    change = UserChange(user_id=user.id, kind=kind, old=old, new=new, reason=need_reason(reason), status="pending",
                        proposed_by_id=admin.id, proposed_at=real_now())
    session.add(change)
    session.flush()
    return change


def _check_role(role: str) -> None:
    if role not in ROLE_NAMES:
        raise ClemError("Please pick a role from the list.", "bad_role")


def ask_person(session: Session, admin: User, name: str, email: str, role: str, reason: str) -> UserChange:
    need(admin, "manage_people")
    name, email = " ".join(name.split()), email.strip().lower()
    _check_role(role)
    if len(name) < 2:
        raise ClemError("Please write the name of the person.", "bad_name")
    if not EMAIL.fullmatch(email):
        raise ClemError("This is not an email address.", "bad_email")
    user = session.scalar(select(User).where(User.email == email))
    if user and user.status != "rejected":
        raise Conflict("A person with this email is already in CLEM.")
    if user is None:
        user = User(username=f"p-{uuid4().hex[:12]}", email=email, password_hash=None)
        session.add(user)
    user.name, user.role, user.status = name, role, "waiting"
    session.flush()
    return _ask(session, admin, user, "add", None, {"name": name, "email": email, "role": role}, reason)


def ask_role(session: Session, admin: User, user_id: int, role: str, reason: str) -> UserChange:
    need(admin, "manage_people")
    _check_role(role)
    user = _person(session, user_id)
    if user.role == role or user.status not in ("active", "invited"):
        raise ClemError(f"{user.name} already has this role, or cannot sign in now.", "bad_choice")
    _keep_one(session, user)
    return _ask(session, admin, user, "role", {"role": user.role}, {"role": role}, reason)


def ask_unblock(session: Session, admin: User, user_id: int, reason: str) -> UserChange:
    need(admin, "manage_people")
    user = _person(session, user_id)
    if user.status != "blocked":
        raise ClemError(f"{user.name} is not blocked.", "bad_choice")
    return _ask(session, admin, user, "unblock", {"status": "blocked"}, {"status": "active"}, reason)


def ask_link(session: Session, admin: User, user_id: int, reason: str) -> UserChange:
    need(admin, "manage_people")
    user = _person(session, user_id)
    if user.status not in ("active", "invited"):
        raise ClemError(f"{user.name} cannot sign in now, so a link would not help.", "bad_choice")
    return _ask(session, admin, user, "link", None, None, reason)


def block(day: Day, admin: User, user_id: int, reason: str) -> None:
    """At once: with the next click this person is out."""
    need(admin, "manage_people")
    session = day.session
    user = _person(session, user_id)
    if user.id == admin.id:
        raise NotAllowed("You cannot block yourself. Another Admin must do it.")
    if user.status not in ("active", "invited"):
        raise ClemError(f"{user.name} cannot sign in anyway.", "bad_choice")
    _keep_one(session, user)
    session.add(UserChange(user_id=user.id, kind="block", old={"status": user.status}, new={"status": "blocked"},
                           reason=need_reason(reason), status="done", proposed_by_id=admin.id, proposed_at=real_now()))
    user.status = "blocked"
    user.session_number += 1
    # What a blocked person asked for must not go through any more, and nothing about them can wait.
    for change in session.scalars(select(UserChange).where(
            UserChange.status == "pending", (UserChange.proposed_by_id == user.id) | (UserChange.user_id == user.id))):
        change.status, change.answer_reason = "rejected", f"{user.name} was blocked."
        change.decided_by_id, change.decided_at = admin.id, real_now()
        if change.kind == "add":
            session.get(User, change.user_id).status = "rejected"
    day.reference_changed()
    _hand_over(day, user)


def _keep_one(session: Session, user: User) -> None:
    """CLEM must never lock itself out."""
    if user.role not in NEVER_EMPTY or user.status != "active":
        return
    others = session.scalar(select(func.count(User.id)).where(
        User.role == user.role, User.status == "active", User.id != user.id))
    if not others:
        raise Conflict(f"{user.name} is the last active {ROLE_NAMES[user.role]}. Add another one first.", "last_one")


def _hand_over(day: Day, user: User) -> None:
    """Open cases go to another person of the role that this person had."""
    role = user.role if user.status == "blocked" else None
    for case in [c for c in day.open_cases() if c.owner_id == user.id]:
        owner = day.owner_for(role or _role_of(case))
        case.owner_id = owner.id
        record(day.session, case, "new_owner", SYSTEM, day.now,
               f"{user.name} no longer works on this. {owner.name} now owns this case.")


def _role_of(case: Case) -> str:
    return "senior" if case.escalated else OWNER_ROLE[case.type]


def answer(day: Day, user: User, change_id: int, approve: bool, reason: str) -> dict:
    """Returns the code for this person, and the link that goes out by email. The code is never saved or sent."""
    need(user, "approve_people")
    session = day.session
    change = session.scalar(select(UserChange).where(UserChange.id == change_id).with_for_update())
    if change is None or change.status != "pending":
        raise Conflict("Someone already answered this. Look at the list again.", "answered")
    if change.proposed_by_id == user.id:
        raise NotAllowed("You asked for this, so another person must approve it.")
    if change.user_id == user.id:
        raise NotAllowed("This is about you, so another person must approve it.")
    person, made = session.get(User, change.user_id), None
    if approve:
        made = _apply(day, person, change)
    elif change.kind == "add":
        person.status = "rejected"
    change.status = "approved" if approve else "rejected"
    change.decided_by_id, change.decided_at = user.id, real_now()
    change.answer_reason = (reason.strip()[:400] or None) if approve else need_reason(reason)
    day.reference_changed()
    if approve and change.kind == "role":
        _hand_over(day, person)
    return {"user_id": person.id, "name": person.name, "email": person.email, "link": made and made[0],
            "code": made and made[1]}


def _apply(day: Day, person: User, change: UserChange) -> tuple[str, str] | None:
    if change.kind == "role":
        if person.role != change.old["role"]:
            raise Conflict(f"{person.name} got another role after this was asked. Reject it.")
        _keep_one(day.session, person)
        person.role = change.new["role"]
        person.session_number += 1
        return None
    if change.kind == "unblock":
        person.status = "active" if person.password_hash else "invited"
        return None if person.password_hash else new_link(day.session, person)
    if change.kind == "add":
        person.status = "invited"
    return new_link(day.session, person)


def list_people(session: Session, user: User) -> dict:
    if not (may(user, "manage_people") or may(user, "approve_people")):
        need(user, "manage_people")
    people = list(session.scalars(select(User).where(User.status != "rejected").order_by(User.id)))
    names = {u.id: u.name for u in session.scalars(select(User))}
    seen = dict(session.execute(select(SignInEvent.user_id, func.max(SignInEvent.at)).where(
        SignInEvent.kind == "signed_in").group_by(SignInEvent.user_id)).all())
    changes = session.scalars(select(UserChange).order_by(UserChange.id.desc()).limit(500))
    return {
        "people": [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "role_name": ROLE_NAMES[u.role],
                    "status": u.status, "demo": u.email is None, "last_sign_in": seen.get(u.id),
                    "link_open": bool(u.email and open_link(session, u))} for u in people],
        "changes": [{"id": c.id, "user_id": c.user_id, "name": names[c.user_id], "kind": c.kind,
                     "what": WORDS.get(c.kind, "is blocked"), "old": c.old, "new": c.new, "reason": c.reason,
                     "status": c.status, "asked_by": names.get(c.proposed_by_id, "Setup"), "asked_at": c.proposed_at,
                     "answered_by": names.get(c.decided_by_id), "answered_at": c.decided_at,
                     "answer_reason": c.answer_reason,
                     "may_answer": c.status == "pending" and may(user, "approve_people")
                     and user.id not in (c.proposed_by_id, c.user_id)} for c in changes],
        "roles": [{"id": key, "name": name} for key, name in ROLE_NAMES.items()],
        "may_manage": may(user, "manage_people"), "may_approve": may(user, "approve_people")}


def first_people(session: Session, people: list[tuple[str, str, str]]) -> list[tuple[User, str, str]]:
    """The first Admin and the first senior of a live system. It works only while there is no active Admin."""
    if session.scalar(select(User.id).where(User.role == "admin", User.status == "active")):
        raise ClemError("CLEM already has an Admin. New people are added on the screen People.")
    made = []
    for name, email, role in people:
        email = email.strip().lower()
        if not EMAIL.fullmatch(email):
            raise ClemError(f"{email} is not an email address.")
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(username=f"p-{uuid4().hex[:12]}", email=email)
            session.add(user)
        user.name, user.role, user.status = " ".join(name.split()), role, "invited"
        session.flush()
        session.add(UserChange(user_id=user.id, kind="add", old=None, new={"name": name, "email": email, "role": role},
                               reason="The first people of this system", status="done", proposed_at=real_now()))
        made.append((user, *new_link(session, user)))
    return made
