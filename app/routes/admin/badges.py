"""Admin rozet yonetimi (CRUD + soft/hard delete). Router ince (CLAUDE.md Bolum 3)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, badge_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.badge import BadgeCreate, BadgeUpdate

router = APIRouter()


@router.get("")
async def list_badges(request: Request, db: AsyncSession = Depends(get_db)):
    badges = await badge_controller.list_all(db)
    return templates.TemplateResponse(request, "admin/badges/list.html", {"badges": badges})


@router.get("/yeni")
async def new_form(request: Request):
    return templates.TemplateResponse(request, "admin/badges/form.html", {"badge": None})


@router.post("/yeni")
async def create_badge(
    request: Request,
    name: str = Form(...),
    bg_color: str = Form("#0d6efd"),
    text_color: str = Form("#ffffff"),
    icon: str = Form(""),
    position: str = Form("start"),
    sort_order: int = Form(0),
    image: UploadFile | None = File(default=None),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BadgeCreate(
            name=name,
            bg_color=bg_color,
            text_color=text_color,
            icon=icon or None,
            position=position,
            sort_order=sort_order,
        )
        badge = await badge_controller.create(db, data, image=image)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin (renkler #RRGGBB formatinda)."
        return templates.TemplateResponse(
            request,
            "admin/badges/form.html",
            {"badge": None, "error": msg},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "badge.create", "badge", badge.id, {"name": badge.name})
    return RedirectResponse("/admin/rozetler?ok=Rozet olusturuldu", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{badge_id}/duzenle")
async def edit_form(request: Request, badge_id: int, db: AsyncSession = Depends(get_db)):
    badge = await badge_controller.get_by_id(db, badge_id)
    return templates.TemplateResponse(request, "admin/badges/form.html", {"badge": badge})


@router.post("/{badge_id}/duzenle")
async def update_badge(
    request: Request,
    badge_id: int,
    name: str = Form(...),
    bg_color: str = Form("#0d6efd"),
    text_color: str = Form("#ffffff"),
    icon: str = Form(""),
    position: str = Form("start"),
    sort_order: int = Form(0),
    is_active: bool = Form(False),
    image: UploadFile | None = File(default=None),
    remove_image: bool = Form(False),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BadgeUpdate(
            name=name,
            bg_color=bg_color,
            text_color=text_color,
            icon=icon or None,
            position=position,
            sort_order=sort_order,
            is_active=is_active,
        )
        await badge_controller.update(db, badge_id, data, image=image, remove_image=remove_image)
    except (ValidationError, AppError) as exc:
        badge = await badge_controller.get_by_id(db, badge_id)
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin (renkler #RRGGBB formatinda)."
        return templates.TemplateResponse(
            request,
            "admin/badges/form.html",
            {"badge": badge, "error": msg},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "badge.update", "badge", badge_id)
    return RedirectResponse("/admin/rozetler?ok=Rozet guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{badge_id}/sil")
async def soft_delete(
    badge_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await badge_controller.soft_delete(db, badge_id)
    await audit_controller.log(db, admin, "badge.soft_delete", "badge", badge_id)
    return RedirectResponse("/admin/rozetler?ok=Rozet pasiflestirildi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{badge_id}/kalici-sil")
async def hard_delete(
    badge_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await badge_controller.hard_delete(db, badge_id)
    await audit_controller.log(db, admin, "badge.hard_delete", "badge", badge_id)
    return RedirectResponse("/admin/rozetler?ok=Rozet kalici silindi", status_code=status.HTTP_303_SEE_OTHER)
