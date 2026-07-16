"""Saf DB erisim katmani: blog okuma sorgulari (storefront).

Yalnizca yayinda (is_active=True) yazilar; kategori eager-load edilir
(lazy-load/MissingGreenlet onlenir). En yeni yazi ustte.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.blog_post import BlogPost


def _base_active():
    return select(BlogPost).where(BlogPost.is_active.is_(True))


async def list_published(
    db: AsyncSession, *, page: int = 1, per_page: int = 9
) -> tuple[list[BlogPost], int]:
    count_stmt = select(func.count()).select_from(BlogPost).where(BlogPost.is_active.is_(True))
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        _base_active()
        .options(selectinload(BlogPost.category))
        .order_by(BlogPost.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def get_published_by_slug(db: AsyncSession, slug: str) -> BlogPost | None:
    stmt = (
        _base_active()
        .where(BlogPost.slug == slug)
        .options(selectinload(BlogPost.category))
    )
    return (await db.execute(stmt)).scalar_one_or_none()
