"""Saf DB erisim katmani: urun okuma sorgulari (CLAUDE.md Bolum 3, opsiyonel)."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.product import Product
from app.models.variant import ProductVariant


def _base_active():
    return select(Product).where(Product.is_active.is_(True))


async def get_active_by_slug(db: AsyncSession, slug: str) -> Product | None:
    stmt = (
        _base_active()
        .where(Product.slug == slug)
        .options(
            selectinload(Product.images),
            selectinload(Product.category),
            # Varyant kombinasyonlari + degerleri (detay sayfasi seciciler icin).
            selectinload(Product.variants).selectinload(ProductVariant.values),
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def featured(db: AsyncSession, limit: int = 8) -> list[Product]:
    stmt = (
        _base_active()
        .where(Product.is_featured.is_(True))
        .options(selectinload(Product.images))
        .order_by(Product.created_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def latest(db: AsyncSession, limit: int = 12) -> list[Product]:
    stmt = (
        _base_active()
        .options(selectinload(Product.images))
        .order_by(Product.created_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def suggest(db: AsyncSession, q: str, limit: int = 8) -> list[Product]:
    """Search bar canli onerileri: isim/SKU'da gecen aktif urunler.

    Prefix eslesmeleri (isim aranan harflerle basliyorsa) once siralanir;
    boylece kullanici harf girdikce en alakali sonuclar ustte cikar.
    """
    term = q.strip()
    if not term:
        return []
    like = f"%{term}%"
    prefix = f"{term}%"
    stmt = (
        _base_active()
        .where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
        .options(selectinload(Product.images))
        .order_by(
            case((Product.name.ilike(prefix), 0), else_=1),
            Product.name.asc(),
        )
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def search(
    db: AsyncSession,
    *,
    category_ids: list[int] | None = None,
    q: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "newest",
    page: int = 1,
    per_page: int = 12,
) -> tuple[list[Product], int]:
    conditions = [Product.is_active.is_(True)]
    if category_ids:
        conditions.append(Product.category_id.in_(category_ids))
    if q:
        like = f"%{q.strip()}%"
        conditions.append(or_(Product.name.ilike(like), Product.description.ilike(like)))
    if min_price is not None:
        conditions.append(Product.price >= min_price)
    if max_price is not None:
        conditions.append(Product.price <= max_price)

    count_stmt = select(func.count()).select_from(Product).where(*conditions)
    total = (await db.execute(count_stmt)).scalar_one()

    order = {
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "name": Product.name.asc(),
        "newest": Product.created_at.desc(),
    }.get(sort, Product.created_at.desc())

    stmt = (
        select(Product)
        .where(*conditions)
        .options(selectinload(Product.images))
        .order_by(order)
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total
