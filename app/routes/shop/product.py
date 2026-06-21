"""Urun detay sayfasi (zoom dahil)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import product_controller
from app.core.database import get_db
from app.core.templating import templates

router = APIRouter()


@router.get("/urun/{slug}")
async def product_detail(request: Request, slug: str, db: AsyncSession = Depends(get_db)):
    product = await product_controller.get_detail(db, slug)
    variant_view = product_controller.build_variant_view(product)
    return templates.TemplateResponse(
        request,
        "shop/product_detail.html",
        {"product": product, "variant_view": variant_view},
    )
