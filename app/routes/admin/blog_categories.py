"""Admin blog kategorisi yonetimi (CRUD + aktif/pasif). Router ince."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, blog_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.blog import BlogCategoryCreate, BlogCategoryUpdate

router = APIRouter()


@router.get("")
async def list_categories(request: Request, db: AsyncSession = Depends(get_db)):
    categories = await blog_controller.list_categories(db)
    return templates.TemplateResponse(
        request, "admin/blog_categories/list.html", {"categories": categories}
    )


@router.get("/yeni")
async def new_form(request: Request):
    return templates.TemplateResponse(
        request, "admin/blog_categories/form.html", {"category": None}
    )


@router.post("/yeni")
async def create_category(
    request: Request,
    name: str = Form(...),
    sort_order: int = Form(0),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BlogCategoryCreate(name=name, sort_order=sort_order)
        category = await blog_controller.create_category(db, data)
    except (ValidationError, AppError):
        return templates.TemplateResponse(
            request,
            "admin/blog_categories/form.html",
            {"category": None, "error": "Lutfen alanlari kontrol edin."},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(
        db, admin, "blog_category.create", "blog_category", category.id, {"name": category.name}
    )
    return RedirectResponse(
        "/admin/blog-kategorileri?ok=Kategori olusturuldu", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/{category_id}/duzenle")
async def edit_form(request: Request, category_id: int, db: AsyncSession = Depends(get_db)):
    category = await blog_controller.get_category(db, category_id)
    return templates.TemplateResponse(
        request, "admin/blog_categories/form.html", {"category": category}
    )


@router.post("/{category_id}/duzenle")
async def update_category(
    request: Request,
    category_id: int,
    name: str = Form(...),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BlogCategoryUpdate(name=name, sort_order=sort_order, is_active=is_active)
        await blog_controller.update_category(db, category_id, data)
    except (ValidationError, AppError):
        category = await blog_controller.get_category(db, category_id)
        return templates.TemplateResponse(
            request,
            "admin/blog_categories/form.html",
            {"category": category, "error": "Lutfen alanlari kontrol edin."},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "blog_category.update", "blog_category", category_id)
    return RedirectResponse(
        "/admin/blog-kategorileri?ok=Kategori guncellendi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/{category_id}/durum")
async def toggle_status(
    category_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    new_state = await blog_controller.toggle_category_active(db, category_id)
    await audit_controller.log(
        db, admin, "blog_category.toggle_active", "blog_category", category_id,
        {"is_active": new_state},
    )
    return RedirectResponse(
        "/admin/blog-kategorileri?ok=Durum guncellendi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/{category_id}/sil")
async def delete_category(
    category_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await blog_controller.soft_delete_category(db, category_id)
    await audit_controller.log(db, admin, "blog_category.soft_delete", "blog_category", category_id)
    return RedirectResponse(
        "/admin/blog-kategorileri?ok=Kategori pasiflestirildi",
        status_code=status.HTTP_303_SEE_OTHER,
    )
