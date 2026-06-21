"""Admin kullanici yonetimi: rol ata, aktif/pasif."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import admin_controller, audit_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User, UserRole

router = APIRouter()


@router.get("")
async def list_users(request: Request, db: AsyncSession = Depends(get_db)):
    users = await admin_controller.list_users(db)
    return templates.TemplateResponse(request, "admin/users/list.html", {"users": users})


@router.post("/{user_id}/rol")
async def set_role(
    user_id: int,
    role: str = Form(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await admin_controller.set_role(db, user_id, UserRole(role))
    except (AppError, ValueError):
        return RedirectResponse("/admin/kullanicilar?err=Rol guncellenemedi", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "user.set_role", "user", user_id, {"role": role})
    return RedirectResponse("/admin/kullanicilar?ok=Rol guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{user_id}/durum")
async def toggle_active(
    user_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await admin_controller.toggle_active(db, user_id, current_admin_id=admin.id)
    except AppError as exc:
        return RedirectResponse(f"/admin/kullanicilar?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "user.toggle_active", "user", user_id)
    return RedirectResponse("/admin/kullanicilar?ok=Kullanici durumu guncellendi", status_code=status.HTTP_303_SEE_OTHER)
