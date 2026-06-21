"""Admin header menu yonetimi (Site Yonetimi > Header).

Kategori CRUD'undan bagimsiz; menu ogeleri elle kurulur. Her oge bir kategoriye
veya statik sayfaya baglanir, parent_id ile 2 seviye dropdown (ince router).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import (
    audit_controller,
    category_controller,
    menu_controller,
    page_controller,
)
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.menu_item import MenuItem
from app.models.user import User
from app.schemas.menu import MenuItemCreate, MenuItemUpdate

router = APIRouter()


async def _form_context(
    db: AsyncSession, item: MenuItem | None = None, error: str | None = None
) -> dict:
    items = await menu_controller.list_all(db)
    # Ust oge secimi: yalnizca top-level ogeler; edit'te kendini haric tut.
    parents = [i for i in items if i.parent_id is None and (not item or i.id != item.id)]
    categories = await category_controller.list_all(db, only_active=True)
    pages = await page_controller.list_all(db)
    return {
        "item": item,
        "parents": parents,
        "categories": categories,
        "pages": pages,
        "error": error,
    }


@router.get("")
async def list_items(request: Request, db: AsyncSession = Depends(get_db)):
    items = await menu_controller.list_all(db)
    by_id = {i.id: i for i in items}
    cats = {c.id: c for c in await category_controller.list_all(db)}
    pages = {p.id: p for p in await page_controller.list_all(db)}
    return templates.TemplateResponse(
        request,
        "admin/header/list.html",
        {"items": items, "by_id": by_id, "cats": cats, "pages": pages},
    )


@router.get("/yeni")
async def new_form(request: Request, db: AsyncSession = Depends(get_db)):
    ctx = await _form_context(db)
    return templates.TemplateResponse(request, "admin/header/form.html", ctx)


@router.post("/yeni")
async def create_item(
    request: Request,
    label: str = Form(...),
    link_type: str = Form(...),
    category_id: str = Form(""),
    page_id: str = Form(""),
    parent_id: str = Form(""),
    sort_order: int = Form(0),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = MenuItemCreate(
            label=label,
            link_type=link_type,
            category_id=int(category_id) if category_id else None,
            page_id=int(page_id) if page_id else None,
            parent_id=int(parent_id) if parent_id else None,
            sort_order=sort_order,
        )
        item = await menu_controller.create(db, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        ctx = await _form_context(db, error=msg)
        return templates.TemplateResponse(
            request, "admin/header/form.html", ctx, status_code=status.HTTP_400_BAD_REQUEST
        )
    await audit_controller.log(db, admin, "menu.create", "menu_item", item.id, {"label": item.label})
    return RedirectResponse("/admin/header?ok=Menu ogesi olusturuldu", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{item_id}/duzenle")
async def edit_form(request: Request, item_id: int, db: AsyncSession = Depends(get_db)):
    item = await menu_controller.get_by_id(db, item_id)
    ctx = await _form_context(db, item=item)
    return templates.TemplateResponse(request, "admin/header/form.html", ctx)


@router.post("/{item_id}/duzenle")
async def update_item(
    request: Request,
    item_id: int,
    label: str = Form(...),
    link_type: str = Form(...),
    category_id: str = Form(""),
    page_id: str = Form(""),
    parent_id: str = Form(""),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        pid = int(parent_id) if parent_id else None
        if pid == item_id:
            pid = None
        data = MenuItemUpdate(
            label=label,
            link_type=link_type,
            category_id=int(category_id) if category_id else None,
            page_id=int(page_id) if page_id else None,
            parent_id=pid,
            sort_order=sort_order,
            is_active=is_active,
        )
        await menu_controller.update(db, item_id, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        item = await menu_controller.get_by_id(db, item_id)
        ctx = await _form_context(db, item=item, error=msg)
        return templates.TemplateResponse(
            request, "admin/header/form.html", ctx, status_code=status.HTTP_400_BAD_REQUEST
        )
    await audit_controller.log(db, admin, "menu.update", "menu_item", item_id)
    return RedirectResponse("/admin/header?ok=Menu ogesi guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{item_id}/sil")
async def delete_item(
    item_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await menu_controller.delete(db, item_id)
    await audit_controller.log(db, admin, "menu.delete", "menu_item", item_id)
    return RedirectResponse("/admin/header?ok=Menu ogesi silindi", status_code=status.HTTP_303_SEE_OTHER)
