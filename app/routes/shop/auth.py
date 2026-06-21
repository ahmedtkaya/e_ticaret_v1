"""Kayit / giris / cikis router'i (SSR form + JWT cookie).

Router ince: dogrulama ve DB islemleri auth_controller'da.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import auth_controller, cart_controller
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import verify_csrf
from app.core.exceptions import AppError
from app.core.rate_limit import limiter
from app.core.security import create_access_token
from app.core.templating import templates
from app.models.user import UserRole
from app.schemas.user import UserCreate

router = APIRouter()


def _set_auth_cookie(response: RedirectResponse, user_id: int) -> None:
    token = create_access_token(user_id)
    response.set_cookie(
        settings.AUTH_COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
    )


# --- Giris ---------------------------------------------------------------
@router.get("/giris")
async def login_form(request: Request):
    return templates.TemplateResponse(request, "shop/auth/login.html", {})


@router.post("/giris")
@limiter.limit("10/minute")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    next: str = Form(default="/"),
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await auth_controller.authenticate(db, email, password)
    except AppError as exc:
        return templates.TemplateResponse(
            request,
            "shop/auth/login.html",
            {"error": exc.message, "email": email},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    # Misafir sepetini uye sepetine tasi
    session_id = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if session_id:
        await cart_controller.merge_guest_into_user(db, session_id=session_id, user=user)

    target = next if next.startswith("/") else "/"
    response = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    _set_auth_cookie(response, user.id)
    response.delete_cookie(settings.SESSION_COOKIE_NAME)
    return response


# --- Admin Giris ---------------------------------------------------------
@router.get("/admin_login")
async def admin_login_form(request: Request):
    return templates.TemplateResponse(request, "admin/login.html", {})


@router.post("/admin_login")
@limiter.limit("10/minute")
async def admin_login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await auth_controller.authenticate(db, email, password)
        if user.role != UserRole.admin:
            # Yonetici olmayan hesap icin bilgi sizdirmadan genel hata ver.
            raise AppError("E-posta veya parola hatali.", status_code=401)
    except AppError as exc:
        return templates.TemplateResponse(
            request,
            "admin/login.html",
            {"error": exc.message, "email": email},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    response = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    _set_auth_cookie(response, user.id)
    return response


# --- Kayit ---------------------------------------------------------------
@router.get("/kayit")
async def register_form(request: Request):
    return templates.TemplateResponse(request, "shop/auth/register.html", {})


@router.post("/kayit")
@limiter.limit("5/minute")
async def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    phone: str = Form(default=""),
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = UserCreate(email=email, password=password, full_name=full_name, phone=phone or None)
        user = await auth_controller.register_user(db, data)
    except (AppError, ValidationError) as exc:
        message = exc.message if isinstance(exc, AppError) else "Lutfen tum alanlari dogru doldurun."
        return templates.TemplateResponse(
            request,
            "shop/auth/register.html",
            {"error": message, "email": email, "full_name": full_name, "phone": phone},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    _set_auth_cookie(response, user.id)
    return response


# --- Cikis ---------------------------------------------------------------
@router.post("/cikis")
async def logout(_: None = Depends(verify_csrf)):
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(settings.AUTH_COOKIE_NAME)
    return response
