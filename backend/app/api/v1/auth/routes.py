"""
File:    app/api/v1/auth/routes.py
Feature: Sign-in
Purpose: Signing in, choosing a password, and the people who may use CLEM.
Moved:   from app/api/routes/auth.py.
"""
from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, get_reference, login_guard
from app.api.schemas.requests import Answer
from app.api.v1.auth.schemas import FirstPassword, Login, NewPerson, NewRole, Why
from app.api.v1.auth.services import people as persons
from app.api.v1.auth.services.links import address, choose_password, link_again, send_link
from app.api.v1.cases.services.case_rows import person
from app.api.v1.cases.services.roles import MAY, ROLE_NAMES, may, need
from app.core.clock import real_now
from app.core.config import get_settings
from app.core.database import read_together, session_scope
from app.core.errors import ClemError, NotFound
from app.core.kind import is_live
from app.core.security import COOKIE, MAX_AGE_SECONDS, NO_PASSWORD, check_password, make_token
from app.models import SignInEvent, User
from app.reference_cache import reference_cache
from app.worker.engine import change_now, changing

router = APIRouter(prefix="/auth", tags=["Sign in"])


def _me(user) -> dict:
    return {**person(user), "role_name": ROLE_NAMES[user.role], "may": [a for a in MAY if may(user, a)],
            "timezone": get_settings().app_timezone, "live": is_live()}


@router.get("/people")
def people() -> list[dict]:
    """The demo people, for the sign-in screen. A live system never tells who works there."""
    if is_live():
        raise NotFound("This list")
    return [{**person(u), "role_name": ROLE_NAMES[u.role]} for u in get_reference().users.values() if u.email is None]


def _note(user: User, kind: str) -> None:
    """Only a line in an add-only list. It changes no figure, so it does not wait for other changes."""
    with session_scope() as session:
        session.add(SignInEvent(user_id=user.id, kind=kind, at=real_now()))


@router.post("/login")
def login(body: Login, response: Response) -> dict:
    name = body.username.strip().lower()
    login_guard.check(name)
    user = next((u for u in get_reference().users.values() if name in (u.username, u.email)), None)
    # The same work for a name that nobody has, so the time does not tell who works here.
    right = check_password(body.password, user.password_hash if user and user.password_hash else NO_PASSWORD)
    if user is None or not right or not user.active or not user.password_hash:
        login_guard.wrong(name)
        if user:
            _note(user, "refused")
        raise ClemError("The user name or password is wrong.", "wrong_password")
    response.set_cookie(COOKIE, make_token(user.id, user.session_number), max_age=MAX_AGE_SECONDS, httponly=True,
                        samesite="strict", secure=get_settings().cookie_secure)
    _note(user, "signed_in")
    return _me(user)


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return _me(user)


@router.post("/first-password")
def first_password(body: FirstPassword) -> dict:
    """The link came by email, and the code from the person who approved."""
    with changing() as session:
        refused = choose_password(session, body.link, body.code.strip(), body.password)
        reference_cache.changed(session)
    if refused:
        raise refused
    return {"ok": True}


people_router = APIRouter(prefix="/people", tags=["People"])


@people_router.get("")
def list_all(user: CurrentUser) -> dict:
    return read_together(lambda session: persons.list_people(session, user))[0]


@people_router.post("")
def add(body: NewPerson, user: CurrentUser) -> dict:
    with changing() as session:
        made = persons.ask_person(session, user, body.name, body.email, body.role, body.reason).id
        reference_cache.changed(session)
    return {"id": made}


@people_router.post("/{user_id}/role")
def role(user_id: int, body: NewRole, user: CurrentUser) -> dict:
    with changing() as session:
        return {"id": persons.ask_role(session, user, user_id, body.role, body.reason).id}


@people_router.post("/{user_id}/unblock")
def unblock(user_id: int, body: Why, user: CurrentUser) -> dict:
    with changing() as session:
        return {"id": persons.ask_unblock(session, user, user_id, body.reason).id}


@people_router.post("/{user_id}/link")
def new_link(user_id: int, body: Why, user: CurrentUser) -> dict:
    with changing() as session:
        return {"id": persons.ask_link(session, user, user_id, body.reason).id}


@people_router.post("/{user_id}/block")
def block(user_id: int, body: Why, user: CurrentUser) -> dict:
    change_now(lambda p: persons.block(p.day, user, user_id, body.reason))
    return {"ok": True}


@people_router.post("/{user_id}/send")
def send_again(user_id: int, user: CurrentUser) -> dict:
    """The email got lost. When no email can leave, the Admin gets the link and passes it on. The code stays with the
    person who approved, so the link alone is not enough."""
    need(user, "manage_people")
    with changing() as session:
        found = session.get(User, user_id)
        if found is None or found.email is None:
            raise NotFound("This person")
        link, name, email = link_again(session, found), found.name, found.email
    sent = send_link(user_id, name, email, link)
    return {"sent": sent, "link": None if sent else address(link)}


@people_router.post("/changes/{change_id}/answer")
def answer(change_id: int, body: Answer, user: CurrentUser) -> dict:
    """The code is shown once, to the person who approves. The link goes to the new person."""
    made = change_now(lambda p: persons.answer(p.day, user, change_id, body.approve, body.reason))
    if not made["link"]:
        return {"code": None, "sent": None, "name": made["name"]}
    sent = send_link(made["user_id"], made["name"], made["email"], made["link"])
    return {"code": made["code"], "sent": sent, "name": made["name"]}
