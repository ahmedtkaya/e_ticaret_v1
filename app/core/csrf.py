"""CSRF korumasi (imzali double-submit token).

itsdangerous ile imzalanan rastgele bir token hem cookie'ye hem de formdaki
gizli alana yazilir. POST/PUT/DELETE'te ikisi karsilastirilir + imza dogrulanir
(CLAUDE.md Bolum 7.3).
"""
from __future__ import annotations

import secrets

from itsdangerous import BadSignature, URLSafeSerializer

from app.core.config import settings

_serializer = URLSafeSerializer(settings.SECRET_KEY, salt="csrf-token")


def generate_csrf_token() -> str:
    return _serializer.dumps(secrets.token_urlsafe(16))


def is_valid_signature(token: str | None) -> bool:
    if not token:
        return False
    try:
        _serializer.loads(token)
        return True
    except BadSignature:
        return False


def tokens_match(cookie_token: str | None, form_token: str | None) -> bool:
    """Double-submit: cookie ve form token'i esit + gecerli imza olmali."""
    if not cookie_token or not form_token:
        return False
    if not secrets.compare_digest(cookie_token, form_token):
        return False
    return is_valid_signature(form_token)
