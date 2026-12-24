"""
File:    app/api/v1/auth/routes.py
Feature: Sign-in
Moved:   from app/api/routes/auth.py. Only the imports changed.
"""
from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, get_reference, login_guard
from app.api.v1.auth.schemas import Login
from app.api.v1.cases.services.case_rows import person
from app.api.v1.cases.services.roles import MAY, ROLE_NAMES, may
from app.core.config import get_settings
from app.core.errors import ClemError
from app.core.security import COOKIE, MAX_AGE_SECONDS, check_password, make_token

router = APIRouter(prefix="/auth", tags=["Sign in"])


def _me(user) -> dict:
    return {**person(user), "role_name": ROLE_NAMES[user.role], "may": [a for a in MAY if may(user, a)],
            "timezone": get_settings().app_timezone}


@router.get("/people")
def people() -> list[dict]:
    """The demo users, for the sign-in screen."""
    return [{**person(u), "role_name": ROLE_NAMES[u.role]} for u in get_reference().users.values()]


@router.post("/login")
def login(body: Login, response: Response) -> dict:
    login_guard.check(body.username)
    user = next((u for u in get_reference().users.values() if u.username == body.username), None)
    if user is None or not check_password(body.password, user.password_hash):
        login_guard.wrong(body.username)
        raise ClemError("The user name or password is wrong.", "wrong_password")
    response.set_cookie(COOKIE, make_token(user.id), max_age=MAX_AGE_SECONDS, httponly=True, samesite="strict",
                        secure=get_settings().cookie_secure)
    return _me(user)


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return _me(user)
