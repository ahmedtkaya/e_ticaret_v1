"""Admin urun yonetimi (CRUD + gorsel + soft/hard delete). Router ince."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import (
    audit_controller,
    badge_controller,
    category_controller,
    product_controller,
    variant_controller,
)
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.product import ProductCreate, ProductUpdate
from app.schemas.variant import ProductVariantCreate, ProductVariantUpdate

router = APIRouter()


def _form_error(exc: ValidationError | AppError) -> str:
    """Kullaniciya gosterilecek TR hata mesaji (Bolum 7.3: ic bilgi sizdirilmaz).

    Pydantic dogrulamalarinda ilk hatanin mesaji gosterilir; SEO alanlarindaki
    "gecerli JSON degil" gibi ozel mesajlar boylece forma yansir.
    """
    if isinstance(exc, AppError):
        return exc.message
    for err in exc.errors():
        msg = str(err.get("msg", ""))
        if msg.startswith("Value error, "):
            return msg[len("Value error, "):]
    return "Lutfen alanlari kontrol edin (fiyat > 0)."


def _seo_form_values(
    seo_title: str, seo_description: str, seo_keywords: str, canonical_url: str,
    structured_data: str,
) -> dict:
    """Hatali kayitta formu tekrar cizerken girilen SEO degerleri kaybolmasin."""
    return {
        "seo_title": seo_title,
        "seo_description": seo_description,
        "seo_keywords": seo_keywords,
        "canonical_url": canonical_url,
        "structured_data": structured_data,
    }


@router.get("")
async def list_products(
    request: Request,
    page: int = 1,
    q: str = "",
    kategori: str = "",
    durum: str = "",
    db: AsyncSession = Depends(get_db),
):
    result = await product_controller.list_for_admin(
        db,
        page=page,
        q=q or None,
        category_id=int(kategori) if kategori else None,
        status=durum or None,
    )
    categories = await category_controller.list_all(db)
    return templates.TemplateResponse(
        request,
        "admin/products/list.html",
        {
            "result": result,
            "categories": categories,
            "f": {"q": q, "kategori": kategori, "durum": durum},
        },
    )


@router.get("/yeni")
async def new_form(request: Request, db: AsyncSession = Depends(get_db)):
    categories = await category_controller.list_all(db)
    badges = await badge_controller.list_all(db, only_active=True)
    return templates.TemplateResponse(
        request,
        "admin/products/form.html",
        {"categories": categories, "badges": badges, "product": None},
    )


@router.post("/yeni")
async def create_product(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    price: str = Form(...),
    stock: int = Form(0),
    category_id: str = Form(""),
    sku: str = Form(""),
    is_featured: bool = Form(False),
    seo_title: str = Form(""),
    seo_description: str = Form(""),
    seo_keywords: str = Form(""),
    canonical_url: str = Form(""),
    structured_data: str = Form(""),
    badge_ids: list[int] = Form(default=[]),
    images: list[UploadFile] = File(default=[]),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = ProductCreate(
            name=name,
            description=description or None,
            price=price,
            stock=stock,
            category_id=int(category_id) if category_id else None,
            sku=sku or None,
            is_featured=is_featured,
            seo_title=seo_title,
            seo_description=seo_description,
            seo_keywords=seo_keywords,
            canonical_url=canonical_url,
            structured_data=structured_data,
        )
        product = await product_controller.create(db, data, images=images, badge_ids=badge_ids)
    except (ValidationError, AppError) as exc:
        categories = await category_controller.list_all(db)
        badges = await badge_controller.list_all(db, only_active=True)
        return templates.TemplateResponse(
            request,
            "admin/products/form.html",
            {
                "categories": categories,
                "badges": badges,
                "product": None,
                "error": _form_error(exc),
                "seo_form": _seo_form_values(
                    seo_title, seo_description, seo_keywords, canonical_url, structured_data
                ),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "product.create", "product", product.id, {"name": product.name})
    return RedirectResponse("/admin/urunler?ok=Urun olusturuldu", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{product_id}/duzenle")
async def edit_form(request: Request, product_id: int, db: AsyncSession = Depends(get_db)):
    product = await product_controller.get_for_admin(db, product_id)
    categories = await category_controller.list_all(db)
    badges = await badge_controller.list_all(db, only_active=True)
    return templates.TemplateResponse(
        request,
        "admin/products/form.html",
        {"categories": categories, "badges": badges, "product": product},
    )


@router.post("/{product_id}/duzenle")
async def update_product(
    request: Request,
    product_id: int,
    name: str = Form(...),
    description: str = Form(""),
    price: str = Form(...),
    stock: int = Form(0),
    category_id: str = Form(""),
    sku: str = Form(""),
    is_featured: bool = Form(False),
    is_active: bool = Form(False),
    seo_title: str = Form(""),
    seo_description: str = Form(""),
    seo_keywords: str = Form(""),
    canonical_url: str = Form(""),
    structured_data: str = Form(""),
    badge_ids: list[int] = Form(default=[]),
    images: list[UploadFile] = File(default=[]),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = ProductUpdate(
            name=name,
            description=description or None,
            price=price,
            stock=stock,
            category_id=int(category_id) if category_id else None,
            sku=sku or None,
            is_featured=is_featured,
            is_active=is_active,
            seo_title=seo_title,
            seo_description=seo_description,
            seo_keywords=seo_keywords,
            canonical_url=canonical_url,
            structured_data=structured_data,
        )
        await product_controller.update(db, product_id, data, images=images, badge_ids=badge_ids)
    except (ValidationError, AppError) as exc:
        product = await product_controller.get_for_admin(db, product_id)
        categories = await category_controller.list_all(db)
        badges = await badge_controller.list_all(db, only_active=True)
        return templates.TemplateResponse(
            request,
            "admin/products/form.html",
            {
                "categories": categories,
                "badges": badges,
                "product": product,
                "error": _form_error(exc),
                "seo_form": _seo_form_values(
                    seo_title, seo_description, seo_keywords, canonical_url, structured_data
                ),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "product.update", "product", product_id)
    return RedirectResponse("/admin/urunler?ok=Urun guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{product_id}/sil")
async def soft_delete(
    product_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await product_controller.soft_delete(db, product_id)
    await audit_controller.log(db, admin, "product.soft_delete", "product", product_id)
    return RedirectResponse("/admin/urunler?ok=Urun pasiflestirildi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{product_id}/durum")
async def toggle_status(
    product_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    new_state = await product_controller.toggle_active(db, product_id)
    await audit_controller.log(
        db, admin, "product.toggle_active", "product", product_id, {"is_active": new_state}
    )
    return RedirectResponse("/admin/urunler?ok=Durum guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{product_id}/kalici-sil")
async def hard_delete(
    product_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await product_controller.hard_delete(db, product_id)
    except AppError as exc:
        return RedirectResponse(
            f"/admin/urunler?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER
        )
    await audit_controller.log(db, admin, "product.hard_delete", "product", product_id)
    return RedirectResponse("/admin/urunler?ok=Urun kalici silindi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{product_id}/gorsel/{image_id}/kapak")
async def make_primary(
    product_id: int,
    image_id: int,
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    await product_controller.set_primary_image(db, product_id, image_id)
    return RedirectResponse(
        f"/admin/urunler/{product_id}/duzenle?ok=Kapak gorseli guncellendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{product_id}/gorsel/{image_id}/sil")
async def remove_image(
    product_id: int,
    image_id: int,
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    await product_controller.delete_image(db, product_id, image_id)
    return RedirectResponse(
        f"/admin/urunler/{product_id}/duzenle?ok=Gorsel silindi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


# --- Urun varyantlari (kombinasyon yonetimi) -----------------------------
@router.get("/{product_id}/varyantlar")
async def variants_page(request: Request, product_id: int, db: AsyncSession = Depends(get_db)):
    product = await product_controller.get_for_admin(db, product_id)
    variants = await variant_controller.list_for_product(db, product_id)
    attributes = await variant_controller.list_attributes(db, only_active=True)
    return templates.TemplateResponse(
        request,
        "admin/products/variants.html",
        {"product": product, "variants": variants, "attributes": attributes},
    )


@router.post("/{product_id}/varyantlar/ekle")
async def add_variant(
    product_id: int,
    value_ids: list[str] = Form(default=[]),
    stock: int = Form(0),
    price_diff: str = Form("0"),
    sku: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        ids = [int(v) for v in value_ids if v]
        data = ProductVariantCreate(
            value_ids=ids, stock=stock, price_diff=price_diff or "0", sku=sku or None
        )
        variant = await variant_controller.add_variant(db, product_id, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Varyant eklenemedi (en az bir deger secin)."
        return RedirectResponse(
            f"/admin/urunler/{product_id}/varyantlar?err={msg}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "product_variant.create", "product_variant", variant.id)
    return RedirectResponse(
        f"/admin/urunler/{product_id}/varyantlar?ok=Varyant eklendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{product_id}/varyantlar/{variant_id}/duzenle")
async def update_variant(
    product_id: int,
    variant_id: int,
    stock: int = Form(0),
    price_diff: str = Form("0"),
    sku: str = Form(""),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = ProductVariantUpdate(
            stock=stock, price_diff=price_diff or "0", sku=sku or None, is_active=is_active
        )
        await variant_controller.update_variant(db, variant_id, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Varyant guncellenemedi."
        return RedirectResponse(
            f"/admin/urunler/{product_id}/varyantlar?err={msg}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "product_variant.update", "product_variant", variant_id)
    return RedirectResponse(
        f"/admin/urunler/{product_id}/varyantlar?ok=Varyant guncellendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{product_id}/varyantlar/{variant_id}/sil")
async def delete_variant(
    product_id: int,
    variant_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await variant_controller.soft_delete_variant(db, variant_id)
    await audit_controller.log(db, admin, "product_variant.soft_delete", "product_variant", variant_id)
    return RedirectResponse(
        f"/admin/urunler/{product_id}/varyantlar?ok=Varyant pasiflestirildi",
        status_code=status.HTTP_303_SEE_OTHER,
    )
