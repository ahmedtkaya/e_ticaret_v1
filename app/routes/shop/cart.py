"""Sepet router'i: JSON 'ekle' (cart.js) + SSR sepet sayfasi + kupon.

Misafir sepeti imzasiz uuid session cookie ile takip edilir; kupon kodu ayri
cookie'de tutulur ve sepet/checkout'ta canli dogrulanir.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import cart_controller, discount_controller
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_optional_user, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User

router = APIRouter()

COUPON_COOKIE = "coupon_code"


def _session_id(request: Request) -> str | None:
    return request.cookies.get(settings.SESSION_COOKIE_NAME)


def _set_session_cookie(response, session_id: str) -> None:
    response.set_cookie(
        settings.SESSION_COOKIE_NAME,
        session_id,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
    )


# --- Badge sayaci --------------------------------------------------------
@router.get("/sayi")
async def cart_count(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=_session_id(request))
    return JSONResponse({"count": await cart_controller.item_count(cart)})


# --- Sepete ekle (JSON) --------------------------------------------------
@router.post("/ekle")
async def add_to_cart(
    request: Request,
    product_id: int = Form(...),
    quantity: int = Form(1),
    variant_id: int | None = Form(None),
    _: None = Depends(verify_csrf),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    session_id = _session_id(request)
    new_session = False
    if user is None and not session_id:
        session_id = uuid.uuid4().hex
        new_session = True

    cart = await cart_controller.get_or_create_cart(db, user=user, session_id=session_id)
    try:
        cart = await cart_controller.add_item(
            db, cart, product_id, max(1, quantity), variant_id=variant_id
        )
    except AppError as exc:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    count = await cart_controller.item_count(cart)
    response = JSONResponse({"ok": True, "count": count})
    if new_session:
        _set_session_cookie(response, session_id)
    return response


# --- Sepet sayfasi -------------------------------------------------------
@router.get("")
async def cart_page(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=_session_id(request))
    coupon_code = request.cookies.get(COUPON_COOKIE)
    calc = None
    coupon_error = None
    clear_coupon = False
    if cart and cart.items:
        try:
            calc = await discount_controller.calculate(
                db, cart, coupon_code=coupon_code, user_id=user.id if user else None
            )
        except AppError as exc:
            coupon_error = exc.message
            clear_coupon = True
            calc = await discount_controller.calculate(db, cart)

    response = templates.TemplateResponse(
        request,
        "shop/cart.html",
        {"cart": cart, "calc": calc, "coupon_code": coupon_code, "coupon_error": coupon_error},
    )
    if clear_coupon:
        response.delete_cookie(COUPON_COOKIE)
    return response


# --- Adet guncelle / sil -------------------------------------------------
@router.post("/guncelle")
async def update_item(
    request: Request,
    item_id: int = Form(...),
    quantity: int = Form(...),
    _: None = Depends(verify_csrf),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=_session_id(request))
    if cart:
        try:
            await cart_controller.update_quantity(db, cart, item_id, quantity)
        except AppError as exc:
            return RedirectResponse(f"/sepet?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse("/sepet", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/sil")
async def delete_item(
    request: Request,
    item_id: int = Form(...),
    _: None = Depends(verify_csrf),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=_session_id(request))
    if cart:
        await cart_controller.remove_item(db, cart, item_id)
    return RedirectResponse("/sepet", status_code=status.HTTP_303_SEE_OTHER)


# --- Kupon ---------------------------------------------------------------
@router.post("/kupon")
async def apply_coupon(
    request: Request,
    code: str = Form(...),
    _: None = Depends(verify_csrf),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=_session_id(request))
    if cart and cart.items:
        try:
            await discount_controller.calculate(
                db, cart, coupon_code=code, user_id=user.id if user else None
            )
        except AppError as exc:
            return RedirectResponse(f"/sepet?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    response = RedirectResponse("/sepet?ok=Kupon uygulandi", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(COUPON_COOKIE, code.strip(), max_age=60 * 60, samesite="lax")
    return response


@router.post("/kupon/kaldir")
async def remove_coupon(_: None = Depends(verify_csrf)):
    response = RedirectResponse("/sepet", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COUPON_COOKIE)
    return response
