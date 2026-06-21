"""Admin > Site Yonetimi: statik icerik sayfalari (Hakkimizda, Iletisim,
Mesafeli Satis Sozlesmesi...) yonetimi.

Ince router: form/Depends al, page_controller cagir, template/redirect don
(CLAUDE.md Bolum 3). Tum mutasyonlarda verify_csrf; islemler audit'lenir.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, page_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User

router = APIRouter()


@router.get("")
async def pages_list(request: Request, db: AsyncSession = Depends(get_db)):
    # Varsayilan sayfalari (eksikse) olustur, sonra listele.
    await page_controller.ensure_default_pages(db)
    pages = await page_controller.list_all(db)
    default_slugs = {spec["slug"] for spec in page_controller.DEFAULT_PAGES}
    return templates.TemplateResponse(
        request, "admin/site/index.html", {"pages": pages, "default_slugs": default_slugs}
    )


@router.post("/yeni")
async def create_page(
    request: Request,
    title: str = Form(...),
    content: str = Form(""),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        page = await page_controller.create(
            db, title=title, content=content, sort_order=sort_order, is_active=is_active
        )
    except AppError as exc:
        return RedirectResponse(
            f"/admin/site-yonetimi?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER
        )
    await audit_controller.log(db, admin, "page.create", "page", entity_id=page.id)
    return RedirectResponse(
        f"/admin/site-yonetimi/{page.id}/duzenle?ok=Sayfa olusturuldu",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/{page_id}/duzenle")
async def edit_page(request: Request, page_id: int, db: AsyncSession = Depends(get_db)):
    page = await page_controller.get_by_id(db, page_id)
    return templates.TemplateResponse(
        request,
        "admin/site/edit.html",
        {"page": page, "is_system": page_controller.is_system_slug(page.slug)},
    )


@router.post("/{page_id}/guncelle")
async def update_page(
    request: Request,
    page_id: int,
    title: str = Form(...),
    content: str = Form(""),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await page_controller.update(
            db,
            page_id,
            title=title,
            content=content,
            sort_order=sort_order,
            is_active=is_active,
        )
    except AppError as exc:
        return RedirectResponse(
            f"/admin/site-yonetimi/{page_id}/duzenle?err={exc.message}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await audit_controller.log(db, admin, "page.update", "page", entity_id=page_id)
    return RedirectResponse(
        f"/admin/site-yonetimi/{page_id}/duzenle?ok=Sayfa guncellendi",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{page_id}/durum")
async def toggle_page(
    page_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)
):
    await page_controller.toggle_active(db, page_id)
    return RedirectResponse("/admin/site-yonetimi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{page_id}/sil")
async def delete_page(
    page_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await page_controller.delete(db, page_id)
    except AppError as exc:
        return RedirectResponse(
            f"/admin/site-yonetimi?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER
        )
    await audit_controller.log(db, admin, "page.delete", "page", entity_id=page_id)
    return RedirectResponse(
        "/admin/site-yonetimi?ok=Sayfa silindi", status_code=status.HTTP_303_SEE_OTHER
    )
