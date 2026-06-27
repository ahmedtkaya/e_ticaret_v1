"""Admin footer menu yonetimi (Site Yonetimi > Footer).

Footer sutun-temelli: ust seviye oge = sutun basligi (link_type='heading'),
alt ogeler = linkler (kategori veya statik sayfa). Header menusunden ayri
(ince router; is mantigi footer_menu_controller'da, CLAUDE.md Bolum 3).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import (
    audit_controller,
    category_controller,
    footer_menu_controller,
    page_controller,
    setting_controller,
)
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.footer_menu_item import FooterMenuItem
from app.models.user import User
from app.schemas.footer_menu import FooterMenuItemCreate, FooterMenuItemUpdate

router = APIRouter()


async def _form_context(
    db: AsyncSession,
    item: FooterMenuItem | None = None,
    error: str | None = None,
    preset: str = "heading",
    parent_preset: int | None = None,
) -> dict:
    items = await footer_menu_controller.list_all(db)
    # Sutun (baslik) secimi: yalnizca top-level ogeler; edit'te kendini haric tut.
    parents = [i for i in items if i.parent_id is None and (not item or i.id != item.id)]
    categories = await category_controller.list_all(db, only_active=True)
    pages = await page_controller.list_all(db)
    return {
        "item": item,
        "parents": parents,
        "categories": categories,
        "pages": pages,
        "error": error,
        # Yeni kayitta hangi tipin/sutunun on-secili gelecegi (baslik vs link).
        "preset": preset,
        "parent_preset": parent_preset,
    }


@router.get("")
async def list_items(request: Request, db: AsyncSession = Depends(get_db)):
    # Bos footer'i onlemek icin varsayilan sayfalar + 'Kurumsal' sutunu seed'lenir.
    await page_controller.ensure_default_pages(db)
    await footer_menu_controller.ensure_default_footer(db)
    items = await footer_menu_controller.list_all(db)
    by_id = {i.id: i for i in items}
    # Sutunlara gore grupla: her basligi kendi alt linkleriyle ardisik goster.
    children_by_parent: dict[int, list] = {}
    for i in items:
        if i.parent_id is not None:
            children_by_parent.setdefault(i.parent_id, []).append(i)
    ordered: list = []
    for h in (i for i in items if i.parent_id is None):
        ordered.append(h)
        ordered.extend(children_by_parent.get(h.id, []))
    placed = {i.id for i in ordered}
    ordered.extend(i for i in items if i.id not in placed)  # guvenlik: sahipsiz oge
    cats = {c.id: c for c in await category_controller.list_all(db)}
    pages = {p.id: p for p in await page_controller.list_all(db)}
    footer_colors = await setting_controller.get_footer_colors(db)
    return templates.TemplateResponse(
        request,
        "admin/footer/list.html",
        {
            "items": ordered,
            "by_id": by_id,
            "cats": cats,
            "pages": pages,
            # Context processor 'footer_colors'i (storefront defaults) admin'de ezdigi
            # icin forma ayri isimle gecilir (announcement_settings deseni gibi).
            "footer_colors_settings": footer_colors,
        },
    )


@router.post("/renkler")
async def save_footer_colors(
    request: Request,
    footer_bg_color: str = Form(""),
    footer_bottom_bg_color: str = Form(""),
    footer_heading_color: str = Form(""),
    footer_link_color: str = Form(""),
    footer_link_hover_color: str = Form(""),
    footer_muted_color: str = Form(""),
    footer_border_color: str = Form(""),
    footer_social_bg_color: str = Form(""),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Form alan adlari "footer_<field>_color" -> controller alan adlari (FOOTER_COLOR_KEYS).
    submitted = {
        "bg_color": footer_bg_color,
        "bottom_bg_color": footer_bottom_bg_color,
        "heading_color": footer_heading_color,
        "link_color": footer_link_color,
        "link_hover_color": footer_link_hover_color,
        "muted_color": footer_muted_color,
        "border_color": footer_border_color,
        "social_bg_color": footer_social_bg_color,
    }
    await setting_controller.set_footer_colors(db, user=admin, **submitted)
    await audit_controller.log(db, admin, "settings.footer_colors.update", "settings")
    return RedirectResponse(
        "/admin/footer?ok=Footer renkleri kaydedildi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/yeni")
async def new_form(
    request: Request,
    tip: str = "",
    parent: str = "",
    db: AsyncSession = Depends(get_db),
):
    # tip=baslik -> sutun basligi; tip=link -> link (parent on-secili gelebilir).
    preset = "page" if tip == "link" else "heading"
    parent_preset = int(parent) if parent.isdigit() else None
    ctx = await _form_context(db, preset=preset, parent_preset=parent_preset)
    return templates.TemplateResponse(request, "admin/footer/form.html", ctx)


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
        data = FooterMenuItemCreate(
            label=label,
            link_type=link_type,
            category_id=int(category_id) if category_id else None,
            page_id=int(page_id) if page_id else None,
            parent_id=int(parent_id) if parent_id else None,
            sort_order=sort_order,
        )
        item = await footer_menu_controller.create(db, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        # Hata sonrasi secili tip/sutun korunsun.
        ctx = await _form_context(
            db,
            error=msg,
            preset=link_type or "heading",
            parent_preset=int(parent_id) if parent_id.isdigit() else None,
        )
        return templates.TemplateResponse(
            request, "admin/footer/form.html", ctx, status_code=status.HTTP_400_BAD_REQUEST
        )
    await audit_controller.log(
        db, admin, "footer_menu.create", "footer_menu_item", item.id, {"label": item.label}
    )
    return RedirectResponse(
        "/admin/footer?ok=Footer ogesi olusturuldu", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/{item_id}/duzenle")
async def edit_form(request: Request, item_id: int, db: AsyncSession = Depends(get_db)):
    item = await footer_menu_controller.get_by_id(db, item_id)
    ctx = await _form_context(db, item=item)
    return templates.TemplateResponse(request, "admin/footer/form.html", ctx)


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
        data = FooterMenuItemUpdate(
            label=label,
            link_type=link_type,
            category_id=int(category_id) if category_id else None,
            page_id=int(page_id) if page_id else None,
            parent_id=pid,
            sort_order=sort_order,
            is_active=is_active,
        )
        await footer_menu_controller.update(db, item_id, data)
    except (ValidationError, AppError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Lutfen alanlari kontrol edin."
        item = await footer_menu_controller.get_by_id(db, item_id)
        ctx = await _form_context(db, item=item, error=msg)
        return templates.TemplateResponse(
            request, "admin/footer/form.html", ctx, status_code=status.HTTP_400_BAD_REQUEST
        )
    await audit_controller.log(db, admin, "footer_menu.update", "footer_menu_item", item_id)
    return RedirectResponse(
        "/admin/footer?ok=Footer ogesi guncellendi", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/{item_id}/sil")
async def delete_item(
    item_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await footer_menu_controller.delete(db, item_id)
    await audit_controller.log(db, admin, "footer_menu.delete", "footer_menu_item", item_id)
    return RedirectResponse(
        "/admin/footer?ok=Footer ogesi silindi", status_code=status.HTTP_303_SEE_OTHER
    )
