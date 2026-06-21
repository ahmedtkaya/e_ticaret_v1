"""Ortak FastAPI Depends'leri.

current_user ContextMiddleware tarafindan request.state'e yuklenir; buradaki
dependency'ler onu okur (ekstra DB sorgusu yok). require_admin / require_customer
yetki kapilaridir (CLAUDE.md Bolum 7.2).
"""
from __future__ import annotations

from fastapi import Depends, Form, Request

from app.core.config import settings
from app.core.csrf import tokens_match
from app.core.exceptions import AuthError, PermissionError_
from app.models.user import User, UserRole


def get_optional_user(request: Request) -> User | None:
    return getattr(request.state, "current_user", None)


def get_current_user(request: Request) -> User:
    user = get_optional_user(request)
    if user is None:
        raise AuthError("Bu sayfa icin giris yapmalisiniz.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.admin:
        raise PermissionError_("Bu alana yalnizca yoneticiler erisebilir.")
    return user


def require_customer(user: User = Depends(get_current_user)) -> User:
    if user.role not in (UserRole.customer, UserRole.admin):
        raise PermissionError_("Bu islem icin musteri hesabi gerekir.")
    return user


async def verify_csrf(
    request: Request,
    csrf_token: str = Form(default=""),
) -> None:
    """POST/PUT/DELETE form'larinda CSRF token dogrular.

    Cookie'deki token ile formdaki token eslesmeli (double-submit).
    """
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if not tokens_match(cookie_token, csrf_token):
        raise PermissionError_("Oturum dogrulamasi basarisiz (CSRF). Sayfayi yenileyin.")
