"""Admin > Iletisim: sayfa icerik ayarlari (baslik, adres, harita, konu
listesi...) + ziyaretci mesajlari (gelen kutusu).

Ince router: form/Depends al, contact_controller cagir, template/redirect don
(CLAUDE.md Bolum 3). Tum mutasyonlarda verify_csrf; islemler audit'lenir.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, contact_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.templating import templates
from app.models.user import User

router = APIRouter()


@router.get("")
async def contact_admin(request: Request, db: AsyncSession = Depends(get_db)):
    cfg = await contact_controller.get_settings(db)
    messages = await contact_controller.list_messages(db)
    unread = await contact_controller.unread_count(db)
    return templates.TemplateResponse(
        request,
        "admin/contact/index.html",
        {"cfg": cfg, "messages": messages, "unread": unread},
    )


@router.post("/ayarlar")
async def save_settings(
    request: Request,
    title: str = Form(""),
    intro: str = Form(""),
    address_title: str = Form(""),
    address: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    map_embed: str = Form(""),
    directions_url: str = Form(""),
    subjects: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await contact_controller.save_settings(
        db,
        title=title,
        intro=intro,
        address_title=address_title,
        address=address,
        phone=phone,
        email=email,
        map_embed=map_embed,
        directions_url=directions_url,
        subjects=subjects,
        user=admin,
    )
    await audit_controller.log(db, admin, "contact.settings", "setting")
    return RedirectResponse(
        "/admin/iletisim?ok=İletişim ayarları kaydedildi.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/mesaj/{message_id}/okundu")
async def toggle_read(
    message_id: int,
    read: bool = Form(True),
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    await contact_controller.mark_read(db, message_id, read=read)
    return RedirectResponse("/admin/iletisim", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/mesaj/{message_id}/sil")
async def delete_message(
    message_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await contact_controller.delete_message(db, message_id)
    await audit_controller.log(
        db, admin, "contact.message.delete", "contact_message", entity_id=message_id
    )
    return RedirectResponse(
        "/admin/iletisim?ok=Mesaj silindi.", status_code=status.HTTP_303_SEE_OTHER
    )
