"""
File:    app/api/v1/auth/services/links.py
Feature: Sign-in
Purpose: The link and the code with which a person chooses a password. The link goes to the person by email. The code is
         shown only to the person who approved. Nobody who has only one of them can use it.
"""
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.clock import real_now
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.errors import ClemError
from app.core.mail import send_mail
from app.core.security import check_password, hash_password
from app.models import SignInEvent, SignInLink, User

VALID_HOURS = 24
MOST_TRIES = 5
SHORTEST = 12
WELL_KNOWN = ("password", "qwerty", "123456", "letmein", "welcome", "iloveyou", "admin", "clem")
DEAD = "This link does not work any more. Ask your Admin for a new one."


def _fingerprint(link: str) -> str:
    return hashlib.sha256(link.encode()).hexdigest()


def new_link(session: Session, user: User) -> tuple[str, str]:
    """A new link and a new code. Every earlier link of this person ends."""
    _end_links(session, user)
    link, code = secrets.token_urlsafe(32), f"{secrets.randbelow(1_000_000):06d}"
    session.add(SignInLink(user_id=user.id, link_fingerprint=_fingerprint(link), code_hash=hash_password(code),
                           valid_until=real_now() + timedelta(hours=VALID_HOURS)))
    return link, code


def _end_links(session: Session, user: User) -> None:
    session.execute(update(SignInLink).where(SignInLink.user_id == user.id, SignInLink.used_at.is_(None))
                    .values(used_at=real_now()))


def open_link(session: Session, user: User) -> SignInLink | None:
    """The link that this person can still use."""
    return session.scalar(select(SignInLink).where(
        SignInLink.user_id == user.id, SignInLink.used_at.is_(None), SignInLink.wrong_tries < MOST_TRIES,
        SignInLink.valid_until > real_now()))


def link_again(session: Session, user: User) -> str:
    """The email got lost. The person gets another link, and the code of the approver stays the same."""
    waiting = open_link(session, user)
    if waiting is None:
        raise ClemError("The old link has ended. Ask for a new link, and another person must approve it.", "no_link")
    link = secrets.token_urlsafe(32)
    waiting.link_fingerprint = _fingerprint(link)
    return link


def address(link: str) -> str:
    # After the "#", so no server and no log ever sees it.
    return f"{get_settings().app_url.rstrip('/')}/welcome#{link}"


def send_link(user_id: int, name: str, email: str, link: str) -> bool:
    """Call this after the change was saved. It says if the email left."""
    with session_scope() as session:
        since = real_now() - timedelta(days=1)
        today = session.scalar(select(func.count(SignInEvent.id)).where(
            SignInEvent.kind == "mail", SignInEvent.at > since))
    if today >= get_settings().mail_daily_limit:
        return False
    sent = send_mail(email, "Choose your password for CLEM", (
        f"Hello {name},\n\nYou can now use CLEM. Open this link and choose your password:\n\n{address(link)}\n\n"
        f"The link works for {VALID_HOURS} hours, and only once. You also need a code with 6 digits. The person who "
        "approved you will tell you the code, for example in a call. Never send the code by email.\n\n"
        "If you did not expect this, do nothing and tell your Admin.\n"))
    if sent:
        with session_scope() as session:
            session.add(SignInEvent(user_id=user_id, kind="mail", at=real_now()))
    return sent


def check_new_password(user: User, password: str) -> None:
    small = password.lower()
    if len(password) < SHORTEST:
        raise ClemError(f"Use at least {SHORTEST} characters. A few words together are easy to remember.", "weak")
    own = [part for part in (*user.name.lower().split(), (user.email or "").split("@")[0]) if len(part) > 3]
    if any(part in small for part in own):
        raise ClemError("Do not use your name or your email in the password.", "weak")
    if len(set(small)) < 6 or any(word in small and len(small) < len(word) + 8 for word in WELL_KNOWN):
        raise ClemError("This password is easy to guess. Use another one.", "weak")


def choose_password(session: Session, link: str, code: str, password: str) -> ClemError | None:
    """Returns the refusal, so that a wrong try is saved too."""
    found = session.scalar(select(SignInLink).where(SignInLink.link_fingerprint == _fingerprint(link))
                           .with_for_update())
    user = session.get(User, found.user_id) if found else None
    if found is None or found.used_at or found.wrong_tries >= MOST_TRIES or found.valid_until <= real_now() \
            or user.status not in ("invited", "active"):
        return ClemError(DEAD, "dead_link")
    if not check_password(code, found.code_hash):
        found.wrong_tries += 1
        left = MOST_TRIES - found.wrong_tries
        return ClemError(f"The code is wrong. You can try {left} more {'time' if left == 1 else 'times'}." if left
                         else DEAD, "wrong_code")
    try:
        check_new_password(user, password)
    except ClemError as weak:
        return weak
    found.used_at = real_now()
    user.password_hash, user.status = hash_password(password), "active"
    user.session_number += 1
    session.add(SignInEvent(user_id=user.id, kind="password_set", at=real_now()))
    return None
