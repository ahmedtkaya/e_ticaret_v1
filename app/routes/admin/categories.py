"""Admin kategori yonetimi (CRUD + parent/child + sirala)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, category_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.category import CategoryCreate, CategoryUpdate

router = APIRouter()


@router.get("")
async def list_categories(request: Request, db: AsyncSession = Depends(get_db)):
    categories = await category_controller.list_all(db)
    by_id = {c.id: c for c in categories}
    return templates.TemplateResponse(
        request, "admin/categories/list.html", {"categories": categories, "by_id": by_id}
    )


@router.get("/yeni")
async def new_form(request: Request, db: AsyncSession = Depends(get_db)):
    categories = await category_controller.list_all(db)
    return templates.TemplateResponse(
        request, "admin/categories/form.html", {"categories": categories, "category": None}
    )


@router.post("/yeni")
async def create_category(
    request: Request,
    name: str = Form(...),
    parent_id: str = Form(""),
    sort_order: int = Form(0),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = CategoryCreate(name=name, parent_id=int(parent_id) if parent_id else None, sort_order=sort_order)
        category = await category_controller.create(db, data)
    except (ValidationError, AppError):
        categories = await category_controller.list_all(db)
        return templates.TemplateResponse(
            request,
            "admin/categories/form.html",
            {"categories": categories, "category": None, "error": "Lutfen alanlari kontrol edin."},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "category.create", "category", category.id, {"name": category.name})
    return RedirectResponse("/admin/kategoriler?ok=Kategori olusturuldu", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{category_id}/duzenle")
async def edit_form(request: Request, category_id: int, db: AsyncSession = Depends(get_db)):
    category = await category_controller.get_by_id(db, category_id)
    categories = await category_controller.list_all(db)
    return templates.TemplateResponse(
        request, "admin/categories/form.html", {"categories": categories, "category": category}
    )


@router.post("/{category_id}/duzenle")
async def update_category(
    request: Request,
    category_id: int,
    name: str = Form(...),
    parent_id: str = Form(""),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Kendini parent yapma engeli
    pid = int(parent_id) if parent_id else None
    if pid == category_id:
        pid = None
    data = CategoryUpdate(name=name, parent_id=pid, sort_order=sort_order, is_active=is_active)
    await category_controller.update(db, category_id, data)
    await audit_controller.log(db, admin, "category.update", "category", category_id)
    return RedirectResponse("/admin/kategoriler?ok=Kategori guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{category_id}/sil")
async def delete_category(
    category_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await category_controller.soft_delete(db, category_id)
    await audit_controller.log(db, admin, "category.soft_delete", "category", category_id)
    return RedirectResponse("/admin/kategoriler?ok=Kategori pasiflestirildi", status_code=status.HTTP_303_SEE_OTHER)
