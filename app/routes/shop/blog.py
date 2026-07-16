"""Storefront blog sayfalari (/blog liste, /blog/{slug} detay) - ince router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.templating import templates
from app.repositories import blog_repository

router = APIRouter()


@router.get("/blog")
async def blog_list(request: Request, page: int = 1, db: AsyncSession = Depends(get_db)):
    page = max(1, page)
    per_page = 9
    posts, total = await blog_repository.list_published(db, page=page, per_page=per_page)
    pages = max(1, (total + per_page - 1) // per_page)
    return templates.TemplateResponse(
        request,
        "shop/blog_list.html",
        {"posts": posts, "total": total, "page": page, "pages": pages},
    )


@router.get("/blog/{slug}")
async def blog_detail(request: Request, slug: str, db: AsyncSession = Depends(get_db)):
    post = await blog_repository.get_published_by_slug(db, slug)
    if not post:
        raise NotFoundError("Blog yazisi bulunamadi.")
    return templates.TemplateResponse(request, "shop/blog_detail.html", {"post": post})
