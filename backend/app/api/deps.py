"""Things every route needs: who is asking, and one place for safe errors."""
from time import monotonic
from typing import Annotated

from fastapi import Depends, Request

from app.core.clock import real_now
from app.core.database import session_scope
from app.core.errors import ClemError
from app.core.security import COOKIE, read_token
from app.models import User
from app.reference_cache import Reference, reference_cache


class NotSignedIn(ClemError):
    status = 401

    def __init__(self) -> None:
        super().__init__("Please sign in.", "not_signed_in")


LOOK_AGAIN = 5.0  # seconds. Another backend may have blocked somebody
_looked = {"at": 0.0}


def get_reference() -> Reference:
    if reference_cache.ready and monotonic() - _looked["at"] < LOOK_AGAIN:
        return reference_cache.ready
    _looked["at"] = monotonic()
    with session_scope() as session:
        return reference_cache.get(session)


def current_user(request: Request) -> User:
    user_id, session_number = read_token(request.cookies.get(COOKIE, "")) or (None, 0)
    user = get_reference().users.get(user_id) if user_id else None
    if user is None or not user.active or user.session_number != session_number:
        raise NotSignedIn()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


class LoginGuard:
    """Slows down password guessing: five wrong tries, then a one minute wait."""

    def __init__(self) -> None:
        self._wrong: dict[str, list[float]] = {}

    def check(self, username: str) -> None:
        now = real_now().timestamp()
        recent = [t for t in self._wrong.get(username, []) if now - t < 60]
        self._wrong[username] = recent
        if len(recent) >= 5:
            raise ClemError("Too many wrong tries. Please wait one minute.", "too_many_tries")

    def wrong(self, username: str) -> None:
        if len(self._wrong) > 1000:
            self._wrong.clear()
        self._wrong.setdefault(username, []).append(real_now().timestamp())


login_guard = LoginGuard()
