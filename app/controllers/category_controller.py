"""Kategori is mantigi (CRUD + agac). Hard delete yok; soft delete (is_active)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.utils import slugify
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryUpdate


async def list_all(db: AsyncSession, only_active: bool = False) -> list[Category]:
    stmt = select(Category).order_by(Category.sort_order, Category.name)
    if only_active:
        stmt = stmt.where(Category.is_active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_by_id(db: AsyncSession, category_id: int) -> Category:
    category = await db.get(Category, category_id)
    if not category:
        raise NotFoundError("Kategori bulunamadi.")
    return category


async def get_by_slug(db: AsyncSession, slug: str) -> Category:
    result = await db.execute(
        select(Category).where(Category.slug == slug, Category.is_active.is_(True))
    )
    category = result.scalar_one_or_none()
    if not category:
        raise NotFoundError("Kategori bulunamadi.")
    return category


async def _unique_slug(db: AsyncSession, name: str, exclude_id: int | None = None) -> str:
    base = slugify(name)
    slug = base
    i = 2
    while True:
        stmt = select(Category.id).where(Category.slug == slug)
        if exclude_id:
            stmt = stmt.where(Category.id != exclude_id)
        exists = (await db.execute(stmt)).first()
        if not exists:
            return slug
        slug = f"{base}-{i}"
        i += 1


async def create(db: AsyncSession, data: CategoryCreate) -> Category:
    category = Category(
        name=data.name,
        slug=await _unique_slug(db, data.name),
        parent_id=data.parent_id or None,
        sort_order=data.sort_order,
    )
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return category


async def update(db: AsyncSession, category_id: int, data: CategoryUpdate) -> Category:
    category = await get_by_id(db, category_id)
    if data.name != category.name:
        category.slug = await _unique_slug(db, data.name, exclude_id=category.id)
    category.name = data.name
    category.parent_id = data.parent_id or None
    category.sort_order = data.sort_order
    category.is_active = data.is_active
    await db.commit()
    await db.refresh(category)
    return category


async def soft_delete(db: AsyncSession, category_id: int) -> None:
    category = await get_by_id(db, category_id)
    category.is_active = False
    await db.commit()
