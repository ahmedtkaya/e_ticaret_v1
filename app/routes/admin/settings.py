"""Admin ayarlar: iyzico key vault (yalnizca require_admin).

Anahtarlar sifreli saklanir; degerler loglanmaz. Form bos birakilirsa mevcut
deger korunur (maskeli alan tekrar kaydedilmez).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, setting_controller
from app.core.config import settings as app_settings
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User

router = APIRouter()


@router.get("")
async def settings_page(request: Request, db: AsyncSession = Depends(get_db)):
    masked = await setting_controller.masked_view(db)
    ready = await setting_controller.is_iyzico_ready(db)
    logos = await setting_controller.get_logos(db)
    # Not: context_processor da 'announcement'/'search_button' enjekte ettigi icin
    # (admin'de varsayilan) template'e farkli isimle gecilir, yoksa ezilir.
    announcement = await setting_controller.get_announcement(db)
    search_button = await setting_controller.get_search_button(db)
    revenue_goal = await setting_controller.get_revenue_goal(db)
    return templates.TemplateResponse(
        request,
        "admin/settings.html",
        {
            "masked": masked,
            "ready": ready,
            "logos": logos,
            "announcement_settings": announcement,
            "search_button_settings": search_button,
            "revenue_goal": revenue_goal,
            "iyzico_env": app_settings.IYZICO_ENV,
            "default_base_url": app_settings.iyzico_base_url,
        },
    )


@router.post("")
async def save_settings(
    request: Request,
    iyzico_api_key: str = Form(""),
    iyzico_secret_key: str = Form(""),
    iyzico_base_url: str = Form(""),
    iyzico_callback_url: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Secret alanlar bos gelirse mevcut deger korunur (degistirme).
    changed = []
    if iyzico_api_key.strip():
        await setting_controller.set_value(db, "iyzico_api_key", iyzico_api_key.strip(), is_secret=True, user=admin)
        changed.append("api_key")
    if iyzico_secret_key.strip():
        await setting_controller.set_value(db, "iyzico_secret_key", iyzico_secret_key.strip(), is_secret=True, user=admin)
        changed.append("secret_key")
    # Non-secret alanlar her zaman set edilir (bos -> temizle)
    await setting_controller.set_value(db, "iyzico_base_url", iyzico_base_url.strip(), is_secret=False, user=admin)
    await setting_controller.set_value(db, "iyzico_callback_url", iyzico_callback_url.strip(), is_secret=False, user=admin)

    # Audit: yalnizca HANGI anahtarlarin guncellendigi loglanir, DEGER ASLA.
    await audit_controller.log(db, admin, "settings.iyzico.update", "settings", detail={"changed": changed or ["urls"]})
    return RedirectResponse("/admin/ayarlar?ok=Ayarlar kaydedildi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/duyuru")
async def save_announcement(
    request: Request,
    announcement_enabled: str = Form(""),
    announcement_text: str = Form(""),
    announcement_bg_color: str = Form(""),
    announcement_text_color: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Checkbox isaretliyse "1" gelir; aksi halde alan hic gelmez (bos string).
    await setting_controller.set_announcement(
        db,
        enabled=bool(announcement_enabled.strip()),
        text=announcement_text,
        bg_color=announcement_bg_color,
        text_color=announcement_text_color,
        user=admin,
    )
    await audit_controller.log(db, admin, "settings.announcement.update", "settings")
    return RedirectResponse(
        "/admin/ayarlar?ok=Duyuru seridi kaydedildi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/ciro-hedefi")
async def save_revenue_goal(
    request: Request,
    revenue_goal: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # type="number" alani nokta ondalik gonderir; virgul de tolere edilir.
    raw = (revenue_goal or "").strip().replace(" ", "").replace(",", ".")
    try:
        goal = Decimal(raw)
    except (InvalidOperation, ValueError):
        return RedirectResponse(
            "/admin/ayarlar?err=Gecersiz hedef tutari", status_code=status.HTTP_303_SEE_OTHER
        )
    if goal <= 0:
        return RedirectResponse(
            "/admin/ayarlar?err=Hedef tutari sifirdan buyuk olmali",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    await setting_controller.set_revenue_goal(db, goal, user=admin)
    await audit_controller.log(db, admin, "settings.revenue_goal.update", "settings")
    return RedirectResponse(
        "/admin/ayarlar?ok=Ciro hedefi kaydedildi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/arama-butonu")
async def save_search_button(
    request: Request,
    search_button_bg_color: str = Form(""),
    search_button_text_color: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await setting_controller.set_search_button(
        db,
        bg_color=search_button_bg_color,
        text_color=search_button_text_color,
        user=admin,
    )
    await audit_controller.log(db, admin, "settings.search_button.update", "settings")
    return RedirectResponse(
        "/admin/ayarlar?ok=Arama butonu rengi kaydedildi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/logo")
async def upload_logo(
    request: Request,
    slot: str = Form(...),
    image: UploadFile = File(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if slot not in setting_controller.LOGO_KEYS:
        return RedirectResponse(
            "/admin/ayarlar?err=Gecersiz logo alani", status_code=status.HTTP_303_SEE_OTHER
        )
    try:
        await setting_controller.set_logo(db, slot=slot, image=image, user=admin)
    except AppError as exc:
        return RedirectResponse(
            f"/admin/ayarlar?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER
        )
    await audit_controller.log(db, admin, "settings.logo.update", "settings", detail={"slot": slot})
    return RedirectResponse(
        "/admin/ayarlar?ok=Logo guncellendi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/logo/sil")
async def remove_logo(
    request: Request,
    slot: str = Form(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if slot in setting_controller.LOGO_KEYS:
        await setting_controller.clear_logo(db, slot=slot, user=admin)
        await audit_controller.log(db, admin, "settings.logo.clear", "settings", detail={"slot": slot})
    return RedirectResponse(
        "/admin/ayarlar?ok=Logo kaldirildi", status_code=status.HTTP_303_SEE_OTHER
    )
