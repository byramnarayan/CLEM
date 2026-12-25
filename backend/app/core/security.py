"""Passwords and login cookies."""
import base64
import hashlib
import hmac
import os

from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.core.config import get_settings

COOKIE = "clem_session"
MAX_AGE_SECONDS = 12 * 3600


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return base64.b64encode(salt + digest).decode()


def check_password(password: str, stored: str) -> bool:
    raw = base64.b64decode(stored)
    digest = hashlib.scrypt(password.encode(), salt=raw[:16], n=2**14, r=8, p=1)
    return hmac.compare_digest(digest, raw[16:])


def _signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt="clem-login")


NO_PASSWORD = hash_password(os.urandom(16).hex())  # nobody knows it


def make_token(user_id: int, session_number: int) -> str:
    return _signer().dumps({"id": user_id, "session": session_number})


def read_token(token: str) -> tuple[int, int] | None:
    """The person, and the number of the session. A block, a new role or a new password ends older sessions."""
    try:
        found = _signer().loads(token, max_age=MAX_AGE_SECONDS)
        return int(found["id"]), int(found.get("session", 0))
    except (BadSignature, KeyError, ValueError, TypeError):
        return None
