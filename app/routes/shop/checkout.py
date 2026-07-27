"""Checkout + iyzico CF router'i.

Akis: /odeme (form) -> /odeme/baslat (order + CF initialize) -> iyzico odeme
sayfasi -> /odeme/callback (token) -> finalize -> payment_result.
Webhook (V3 imza) ayri endpoint'te (Faz 9).
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, status
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import cart_controller, discount_controller, order_controller, payment_controller
from app.core import geo
from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user, require_customer, verify_csrf
from app.core.exceptions import AppError
from app.core.rate_limit import limiter
from app.core.templating import templates
from app.models.user import User
from app.schemas.order import CheckoutInfo

router = APIRouter()

COUPON_COOKIE = "coupon_code"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "127.0.0.1"


@router.get("/odeme")
async def checkout_page(
    request: Request,
    user: User = Depends(require_customer),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=None)
    if not cart or not cart.items:
        return RedirectResponse("/sepet", status_code=status.HTTP_303_SEE_OTHER)
    coupon_code = request.cookies.get(COUPON_COOKIE)
    try:
        calc = await discount_controller.calculate(db, cart, coupon_code=coupon_code, user_id=user.id)
    except AppError:
        calc = await discount_controller.calculate(db, cart)
    return templates.TemplateResponse(
        request,
        "shop/checkout.html",
        {"cart": cart, "calc": calc, "user": user, "districts": geo.districts_by_province()},
    )


@router.post("/odeme/baslat")
@limiter.limit("10/minute")
async def start_payment(
    request: Request,
    full_name: str = Form(...),
    phone: str = Form(...),
    identity_number: str = Form(...),
    address: str = Form(...),
    city: str = Form(...),
    district: str = Form(...),
    country: str = Form("Türkiye"),
    zip_code: str = Form(""),
    _: None = Depends(verify_csrf),
    user: User = Depends(require_customer),
    db: AsyncSession = Depends(get_db),
):
    cart = await cart_controller.get_cart(db, user=user, session_id=None)
    if not cart or not cart.items:
        return RedirectResponse("/sepet", status_code=status.HTTP_303_SEE_OTHER)

    coupon_code = request.cookies.get(COUPON_COOKIE)
    try:
        info = CheckoutInfo(
            full_name=full_name, phone=phone, identity_number=identity_number,
            email=user.email, address=address, city=city, district=district,
            country=country, zip_code=zip_code or None,
        )
        calc = await discount_controller.calculate(db, cart, coupon_code=coupon_code, user_id=user.id)
        # Siparis DB'ye YAZILMAZ; yalnizca taslak uretilir. Kayit, odeme
        # onaylandiginda payment_controller.finalize icinde olusur (Bolum 5.1).
        draft = order_controller.build_draft(
            user=user, calc=calc,
            billing=info.as_stored_address(), shipping=info.as_stored_address(),
        )
        cf = await payment_controller.start_checkout(
            db, draft=draft, user=user, info=info, client_ip=_client_ip(request),
        )
    except (AppError, ValidationError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen tum alanlari dogru doldurun."
        return RedirectResponse(f"/odeme?err={msg}", status_code=status.HTTP_303_SEE_OTHER)

    return templates.TemplateResponse(
        request,
        "shop/checkout_pay.html",
        {
            "checkout_form_content": cf["checkoutFormContent"],
            "payment_page_url": cf["paymentPageUrl"],
            "order_number": draft["order_number"],
        },
    )


@router.api_route("/odeme/callback", methods=["POST", "GET"])
async def payment_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    # iyzico callback'i token'i POST eder (CSRF YOK; dis kaynak).
    token = ""
    if request.method == "POST":
        form = await request.form()
        token = str(form.get("token", ""))
    else:
        token = request.query_params.get("token", "")

    order, success, message = await payment_controller.handle_result(db, token)

    response = templates.TemplateResponse(
        request,
        "shop/payment_result.html",
        {"success": success, "message": message, "order": order},
    )
    if success:
        response.delete_cookie(COUPON_COOKIE)
    return response


# --- Webhook (V3 imza) --------------------------------------------------
async def _run_webhook(payload: dict, signature: str | None) -> None:
    # Arka plan: kendi DB session'i ile dogrula + idempotent finalize.
    async with SessionLocal() as db:
        try:
            await payment_controller.process_webhook(db, payload, signature)
        except Exception:  # noqa: BLE001 - webhook sessizce yutulur, iyzico tekrar dener
            pass


@router.post("/odeme/webhook")
@limiter.limit("120/minute")
async def payment_webhook(request: Request, background: BackgroundTasks):
    # Hizli 200 don; agir isi (retrieve + finalize) arka plana al (CLAUDE.md 5.5).
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        form = await request.form()
        payload = dict(form)

    signature = request.headers.get("X-IYZ-SIGNATURE-V3")
    background.add_task(_run_webhook, payload, signature)
    return PlainTextResponse("OK", status_code=status.HTTP_200_OK)


# --- Hesabim ------------------------------------------------------------
@router.get("/hesabim/siparisler")
async def my_orders(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    orders = await order_controller.list_user_orders(db, user.id)
    return templates.TemplateResponse(request, "shop/my_orders.html", {"orders": orders})


@router.get("/hesabim/siparis/{order_number}")
async def my_order_detail(
    request: Request,
    order_number: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    order = await order_controller.get_by_number(db, order_number)
    if not order or order.user_id != user.id:
        return RedirectResponse("/hesabim/siparisler", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(request, "shop/order_detail.html", {"order": order})
