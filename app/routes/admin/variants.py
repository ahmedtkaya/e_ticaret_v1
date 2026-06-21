"""Admin varyant katalogu: tip (Renk, Olcu) + degerleri (Kirmizi, M).

Ince router (CLAUDE.md Bolum 3): is mantigi variant_controller'da. Mutasyonlarda
verify_csrf, basarida audit log + 303 redirect.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, variant_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.variant import (
    VariantAttributeCreate,
    VariantAttributeUpdate,
    VariantValueCreate,
    VariantValueUpdate,
)

router = APIRouter()


@router.get("")
async def list_attributes(request: Request, db: AsyncSession = Depends(get_db)):
    attributes = await variant_controller.list_attributes(db)
    return templates.TemplateResponse(
        request, "admin/variants/list.html", {"attributes": attributes}
    )


# --- Varyant tipi --------------------------------------------------------
@router.post("/yeni")
async def create_attribute(
    request: Request,
    name: str = Form(...),
    sort_order: int = Form(0),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = VariantAttributeCreate(name=name, sort_order=sort_order)
        attribute = await variant_controller.create_attribute(db, data)
    except (ValidationError, AppError):
        return RedirectResponse(
            "/admin/varyantlar?err=Varyant tipi olusturulamadi (alanlari kontrol edin).",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(
        db, admin, "variant_attribute.create", "variant_attribute", attribute.id, {"name": attribute.name}
    )
    return RedirectResponse(
        "/admin/varyantlar?ok=Varyant tipi olusturuldu", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/{attribute_id}/duzenle")
async def edit_form(request: Request, attribute_id: int, db: AsyncSession = Depends(get_db)):
    attribute = await variant_controller.get_attribute(db, attribute_id)
    return templates.TemplateResponse(
        request, "admin/variants/form.html", {"attribute": attribute}
    )


@router.post("/{attribute_id}/duzenle")
async def update_attribute(
    attribute_id: int,
    name: str = Form(...),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = VariantAttributeUpdate(name=name, sort_order=sort_order, is_active=is_active)
        await variant_controller.update_attribute(db, attribute_id, data)
    except (ValidationError, AppError):
        return RedirectResponse(
            f"/admin/varyantlar/{attribute_id}/duzenle?err=Guncellenemedi.",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "variant_attribute.update", "variant_attribute", attribute_id)
    return RedirectResponse(
        "/admin/varyantlar?ok=Varyant tipi guncellendi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/{attribute_id}/sil")
async def delete_attribute(
    attribute_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await variant_controller.soft_delete_attribute(db, attribute_id)
    await audit_controller.log(db, admin, "variant_attribute.soft_delete", "variant_attribute", attribute_id)
    return RedirectResponse(
        "/admin/varyantlar?ok=Varyant tipi pasiflestirildi", status_code=status.HTTP_303_SEE_OTHER
    )


# --- Varyant degeri ------------------------------------------------------
@router.post("/{attribute_id}/deger")
async def create_value(
    attribute_id: int,
    value: str = Form(...),
    sort_order: int = Form(0),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = VariantValueCreate(attribute_id=attribute_id, value=value, sort_order=sort_order)
        v = await variant_controller.create_value(db, data)
    except (ValidationError, AppError):
        return RedirectResponse(
            f"/admin/varyantlar/{attribute_id}/duzenle?err=Deger eklenemedi.",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "variant_value.create", "variant_value", v.id, {"value": v.value})
    return RedirectResponse(
        f"/admin/varyantlar/{attribute_id}/duzenle?ok=Deger eklendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/deger/{value_id}/duzenle")
async def update_value(
    value_id: int,
    attribute_id: int = Form(...),
    value: str = Form(...),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = VariantValueUpdate(value=value, sort_order=sort_order, is_active=is_active)
        await variant_controller.update_value(db, value_id, data)
    except (ValidationError, AppError):
        return RedirectResponse(
            f"/admin/varyantlar/{attribute_id}/duzenle?err=Deger guncellenemedi.",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "variant_value.update", "variant_value", value_id)
    return RedirectResponse(
        f"/admin/varyantlar/{attribute_id}/duzenle?ok=Deger guncellendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/deger/{value_id}/sil")
async def delete_value(
    value_id: int,
    attribute_id: int = Form(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await variant_controller.soft_delete_value(db, value_id)
    await audit_controller.log(db, admin, "variant_value.soft_delete", "variant_value", value_id)
    return RedirectResponse(
        f"/admin/varyantlar/{attribute_id}/duzenle?ok=Deger pasiflestirildi",
        status_code=status.HTTP_303_SEE_OTHER,
    )
