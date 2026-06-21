"""Kimlik dogrulama yardimcilari: bcrypt parola hash + JWT uret/coz.

CLAUDE.md Bolum 7.2: parolalar dogrudan `bcrypt` ile hashlenir (passlib degil);
JWT HttpOnly cookie'de tutulur.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings


# --- Parola ---------------------------------------------------------------
def hash_password(password: str) -> str:
    """Duz parolayi bcrypt ile hashler."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Duz parolayi hash ile karsilastirir."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --- JWT ------------------------------------------------------------------
def create_access_token(subject: str | int, extra: dict | None = None) -> str:
    """Verilen subject (user id) icin imzali JWT uretir."""
    now = datetime.now(timezone.utc)
    payload: dict = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """JWT'yi cozer; gecersiz/suresi dolmus ise None doner."""
    try:
        return jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.PyJWTError:
        return None
