"""slowapi rate limiter (login/checkout/webhook uclari icin).

Redis varsa onu, yoksa in-memory backend kullanir. Route'lar bu limiter'i
import edip @limiter.limit("5/minute") gibi dekoratorler ekler. Dekoratorlu
route'lar imzalarinda `request: Request` bulundurmalidir.
"""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.REDIS_URL or "memory://",
    default_limits=[],
)
