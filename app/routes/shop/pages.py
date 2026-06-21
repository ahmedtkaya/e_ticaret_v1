"""Storefront statik icerik sayfasi (/sayfa/{slug}) - ince router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import page_controller
from app.core.database import get_db
from app.core.templating import templates

router = APIRouter()


@router.get("/sayfa/iletisim")
async def iletisim_redirect():
    # Iletisim icin ozel form+harita sayfasi var (/iletisim). Footer ve eski
    # baglantilar /sayfa/iletisim'e geldiginde oraya yonlendir.
    return RedirectResponse("/iletisim", status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.get("/sayfa/{slug}")
async def page_detail(request: Request, slug: str, db: AsyncSession = Depends(get_db)):
    page = await page_controller.get_active_by_slug(db, slug)
    return templates.TemplateResponse(request, "shop/page.html", {"page": page})
