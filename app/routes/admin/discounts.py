"""Admin indirim yonetimi: urun/kategori bazli + sepet bazli (kupon)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, category_controller, discount_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.discount import CartDiscountCreate, ProductDiscountCreate

router = APIRouter()


def _none(v: str) -> str | None:
    return v if v not in ("", None) else None


@router.get("")
async def list_discounts(request: Request, db: AsyncSession = Depends(get_db)):
    product_discounts = await discount_controller.list_product_discounts(db)
    coupons = await discount_controller.list_coupons(db)
    return templates.TemplateResponse(
        request,
        "admin/discounts/list.html",
        {"product_discounts": product_discounts, "coupons": coupons},
    )


# --- Urun/kategori bazli indirim ----------------------------------------
@router.get("/urun/yeni")
async def new_product_discount(request: Request, db: AsyncSession = Depends(get_db)):
    from app.controllers import product_controller

    categories = await category_controller.list_all(db, only_active=True)
    products = (await product_controller.list_for_admin(db, per_page=500))["items"]
    return templates.TemplateResponse(
        request,
        "admin/discounts/product_form.html",
        {"categories": categories, "products": products},
    )


@router.post("/urun/yeni")
async def create_product_discount(
    request: Request,
    target: str = Form("product"),  # product | category
    product_id: str = Form(""),
    category_id: str = Form(""),
    discount_type: str = Form(...),
    value: str = Form(...),
    starts_at: str = Form(""),
    ends_at: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = ProductDiscountCreate(
            product_id=int(product_id) if (target == "product" and product_id) else None,
            category_id=int(category_id) if (target == "category" and category_id) else None,
            discount_type=discount_type,
            value=value,
            starts_at=_none(starts_at),
            ends_at=_none(ends_at),
        )
        await discount_controller.create_product_discount(db, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        return RedirectResponse(f"/admin/indirimler?err={msg}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "discount.product.create", "product_discount")
    return RedirectResponse("/admin/indirimler?ok=Indirim eklendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/urun/{discount_id}/durum")
async def toggle_product_discount(
    discount_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)
):
    await discount_controller.toggle_product_discount(db, discount_id)
    return RedirectResponse("/admin/indirimler", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/urun/{discount_id}/sil")
async def delete_product_discount(
    discount_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)
):
    await discount_controller.delete_product_discount(db, discount_id)
    return RedirectResponse("/admin/indirimler?ok=Indirim silindi", status_code=status.HTTP_303_SEE_OTHER)


# --- Kupon (sepet bazli) -------------------------------------------------
@router.get("/kupon/yeni")
async def new_coupon(request: Request):
    return templates.TemplateResponse(request, "admin/discounts/coupon_form.html", {})


@router.post("/kupon/yeni")
async def create_coupon(
    request: Request,
    code: str = Form(""),
    discount_type: str = Form(...),
    value: str = Form("0"),
    min_cart_total: str = Form(""),
    max_discount: str = Form(""),
    usage_limit: str = Form(""),
    per_user_limit: str = Form(""),
    starts_at: str = Form(""),
    ends_at: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = CartDiscountCreate(
            code=_none(code),
            discount_type=discount_type,
            value=value or "0",
            min_cart_total=_none(min_cart_total),
            max_discount=_none(max_discount),
            usage_limit=int(usage_limit) if usage_limit else None,
            per_user_limit=int(per_user_limit) if per_user_limit else None,
            starts_at=_none(starts_at),
            ends_at=_none(ends_at),
        )
        await discount_controller.create_coupon(db, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        return RedirectResponse(f"/admin/indirimler?err={msg}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "discount.coupon.create", "cart_discount")
    return RedirectResponse("/admin/indirimler?ok=Kupon eklendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/kupon/{coupon_id}/durum")
async def toggle_coupon(
    coupon_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)
):
    await discount_controller.toggle_coupon(db, coupon_id)
    return RedirectResponse("/admin/indirimler", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/kupon/{coupon_id}/sil")
async def delete_coupon(
    coupon_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)
):
    await discount_controller.delete_coupon(db, coupon_id)
    return RedirectResponse("/admin/indirimler?ok=Kupon silindi", status_code=status.HTTP_303_SEE_OTHER)
