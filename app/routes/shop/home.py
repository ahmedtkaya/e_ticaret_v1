"""Storefront ana sayfa + kategori listeleme + arama (ince router)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import content_controller, product_controller
from app.controllers.category_controller import get_by_slug
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.templating import templates

router = APIRouter()


def _to_decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError):
        return None


@router.get("/")
async def home(request: Request, db: AsyncSession = Depends(get_db)):
    sections = await product_controller.home_sections(db)
    sliders = await content_controller.active_sliders(db)
    stories = await content_controller.active_stories(db)
    return templates.TemplateResponse(
        request,
        "shop/home.html",
        {
            "sliders": sliders,
            "stories": stories,
            "featured": sections["featured"],
            "latest": sections["latest"],
        },
    )


@router.get("/kategori/{slug}")
async def category_page(
    request: Request,
    slug: str,
    sort: str = Query("newest"),
    page: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_db),
):
    category = await get_by_slug(db, slug)
    result = await product_controller.list_for_shop(
        db, category=category, sort=sort, page=page
    )
    return templates.TemplateResponse(
        request,
        "shop/product_list.html",
        {"title": category.name, "result": result, "sort": sort, "category": category},
    )


@router.get("/api/arama/oneri")
@limiter.limit("30/minute")
async def search_suggest(
    request: Request,
    q: str = Query("", max_length=100),
    db: AsyncSession = Depends(get_db),
):
    """Search bar canli onerileri (JSON). En az 2 karakter."""
    term = q.strip()
    if len(term) < 2:
        return JSONResponse({"items": []})
    items = await product_controller.suggest(db, term, limit=8)
    return JSONResponse({"items": items})


@router.get("/arama")
async def search_page(
    request: Request,
    q: str = Query(""),
    sort: str = Query("newest"),
    min_price: str | None = Query(None),
    max_price: str | None = Query(None),
    page: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_db),
):
    result = await product_controller.list_for_shop(
        db,
        q=q or None,
        sort=sort,
        min_price=_to_decimal(min_price),
        max_price=_to_decimal(max_price),
        page=page,
    )
    return templates.TemplateResponse(
        request,
        "shop/product_list.html",
        {"title": f'"{q}" icin sonuclar' if q else "Tum Urunler", "result": result, "sort": sort, "q": q},
    )
