"""Blog is mantigi: kategori + yazi CRUD, kapak gorseli, HTML sanitize.

Kategori/urun controller kalibini takip eder (modul duzeyi async fonksiyonlar,
ilk arg db). Yazi govdesi zengin metin editorunden HTML olarak gelir ve
kaydedilmeden once _sanitize_html ile temizlenir (stored XSS koruması,
CLAUDE.md Bolum 7); boylece storefront'ta guvenle `|safe` render edilir.
Hard delete yok; soft delete (is_active).
"""
from __future__ import annotations

import bleach
from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError
from app.core.utils import save_image, slugify
from app.models.blog_category import BlogCategory
from app.models.blog_post import BlogPost
from app.schemas.blog import (
    BlogCategoryCreate,
    BlogCategoryUpdate,
    BlogPostCreate,
    BlogPostUpdate,
)

# Editorden gelen govdede izin verilen etiket/oznitelikler. Disindaki her sey
# (script, style, on* olaylari, iframe vb.) sokulur.
_ALLOWED_TAGS = [
    "p", "br", "strong", "b", "em", "i", "u", "s", "h2", "h3", "h4",
    "ul", "ol", "li", "a", "blockquote", "img", "pre", "code", "span",
]
_ALLOWED_ATTRS = {
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "title"],
    "span": ["class"],
}
_ALLOWED_PROTOCOLS = ["http", "https", "mailto"]


def _sanitize_html(html: str) -> str:
    """Editor HTML'ini izin listesi ile temizler (stored XSS koruması)."""
    cleaned = bleach.clean(
        html or "",
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        protocols=_ALLOWED_PROTOCOLS,
        strip=True,
    )
    return cleaned.strip()


# --- Blog kategorisi ----------------------------------------------------
async def list_categories(db: AsyncSession, only_active: bool = False) -> list[BlogCategory]:
    stmt = select(BlogCategory).order_by(BlogCategory.sort_order, BlogCategory.name)
    if only_active:
        stmt = stmt.where(BlogCategory.is_active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_category(db: AsyncSession, category_id: int) -> BlogCategory:
    category = await db.get(BlogCategory, category_id)
    if not category:
        raise NotFoundError("Blog kategorisi bulunamadi.")
    return category


async def _unique_category_slug(
    db: AsyncSession, name: str, exclude_id: int | None = None
) -> str:
    base = slugify(name)
    slug = base
    i = 2
    while True:
        stmt = select(BlogCategory.id).where(BlogCategory.slug == slug)
        if exclude_id:
            stmt = stmt.where(BlogCategory.id != exclude_id)
        if not (await db.execute(stmt)).first():
            return slug
        slug = f"{base}-{i}"
        i += 1


async def create_category(db: AsyncSession, data: BlogCategoryCreate) -> BlogCategory:
    category = BlogCategory(
        name=data.name,
        slug=await _unique_category_slug(db, data.name),
        sort_order=data.sort_order,
    )
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return category


async def update_category(
    db: AsyncSession, category_id: int, data: BlogCategoryUpdate
) -> BlogCategory:
    category = await get_category(db, category_id)
    if data.name != category.name:
        category.slug = await _unique_category_slug(db, data.name, exclude_id=category.id)
    category.name = data.name
    category.sort_order = data.sort_order
    category.is_active = data.is_active
    await db.commit()
    await db.refresh(category)
    return category


async def toggle_category_active(db: AsyncSession, category_id: int) -> bool:
    category = await get_category(db, category_id)
    category.is_active = not category.is_active
    await db.commit()
    return category.is_active


async def soft_delete_category(db: AsyncSession, category_id: int) -> None:
    category = await get_category(db, category_id)
    category.is_active = False
    await db.commit()


# --- Blog yazisi (admin) ------------------------------------------------
async def list_for_admin(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 20,
    *,
    q: str | None = None,
    category_id: int | None = None,
    status: str | None = None,
) -> dict:
    """Admin blog listesi + opsiyonel filtre (baslik / kategori / durum).

    status: "aktif" -> sadece aktif, "pasif" -> sadece pasif, aksi -> hepsi.
    """
    conditions = []
    if q:
        conditions.append(BlogPost.title.ilike(f"%{q.strip()}%"))
    if category_id:
        conditions.append(BlogPost.category_id == category_id)
    if status == "aktif":
        conditions.append(BlogPost.is_active.is_(True))
    elif status == "pasif":
        conditions.append(BlogPost.is_active.is_(False))

    count_stmt = select(func.count()).select_from(BlogPost)
    stmt = (
        select(BlogPost)
        .options(selectinload(BlogPost.category))
        .order_by(BlogPost.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    for cond in conditions:
        count_stmt = count_stmt.where(cond)
        stmt = stmt.where(cond)

    total = (await db.execute(count_stmt)).scalar_one()
    items = list((await db.execute(stmt)).scalars().all())
    pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "total": total, "page": page, "pages": pages}


async def get_for_admin(db: AsyncSession, post_id: int) -> BlogPost:
    stmt = (
        select(BlogPost)
        .where(BlogPost.id == post_id)
        .options(selectinload(BlogPost.category))
    )
    post = (await db.execute(stmt)).scalar_one_or_none()
    if not post:
        raise NotFoundError("Blog yazisi bulunamadi.")
    return post


async def _unique_post_slug(
    db: AsyncSession, title: str, exclude_id: int | None = None
) -> str:
    base = slugify(title)
    slug = base
    i = 2
    while True:
        stmt = select(BlogPost.id).where(BlogPost.slug == slug)
        if exclude_id:
            stmt = stmt.where(BlogPost.id != exclude_id)
        if not (await db.execute(stmt)).first():
            return slug
        slug = f"{base}-{i}"
        i += 1


async def create_post(
    db: AsyncSession, data: BlogPostCreate, cover: UploadFile | None = None
) -> BlogPost:
    post = BlogPost(
        title=data.title,
        slug=await _unique_post_slug(db, data.title),
        body=_sanitize_html(data.body),
        excerpt=data.excerpt,
        category_id=data.category_id or None,
    )
    if cover and cover.filename:
        post.cover_image = await save_image(cover, subdir="blog")
    db.add(post)
    await db.commit()
    await db.refresh(post)
    return post


async def update_post(
    db: AsyncSession,
    post_id: int,
    data: BlogPostUpdate,
    cover: UploadFile | None = None,
) -> BlogPost:
    post = await get_for_admin(db, post_id)
    if data.title != post.title:
        post.slug = await _unique_post_slug(db, data.title, exclude_id=post.id)
    post.title = data.title
    post.body = _sanitize_html(data.body)
    post.excerpt = data.excerpt
    post.category_id = data.category_id or None
    post.is_active = data.is_active
    # Yeni kapak yuklendiyse degistir; yoksa mevcut kapak korunur.
    if cover and cover.filename:
        post.cover_image = await save_image(cover, subdir="blog")
    await db.commit()
    await db.refresh(post)
    return post


async def toggle_post_active(db: AsyncSession, post_id: int) -> bool:
    post = await get_for_admin(db, post_id)
    post.is_active = not post.is_active
    await db.commit()
    return post.is_active


async def soft_delete_post(db: AsyncSession, post_id: int) -> None:
    post = await get_for_admin(db, post_id)
    post.is_active = False
    await db.commit()
