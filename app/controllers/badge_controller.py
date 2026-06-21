"""Rozet is mantigi (CRUD + urune atama yardimcilari).

Rozetler admin tanimli etiketlerdir; urunlere cok-cok baglanir. Pasiflestirme
soft delete (is_active) iledir (CLAUDE.md Bolum 6.3). Rozet kalici silinebilir
(siparis gecmisine bagli degil); silince product_badges satirlari CASCADE ile
temizlenir.
"""
from __future__ import annotations

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError
from app.core.utils import save_image, slugify
from app.models.badge import Badge
from app.schemas.badge import BadgeCreate, BadgeUpdate


def _has_upload(image: UploadFile | None) -> bool:
    return bool(image and image.filename)


async def list_all(db: AsyncSession, only_active: bool = False) -> list[Badge]:
    stmt = select(Badge).order_by(Badge.sort_order, Badge.name)
    if only_active:
        stmt = stmt.where(Badge.is_active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_by_id(db: AsyncSession, badge_id: int) -> Badge:
    badge = await db.get(Badge, badge_id)
    if not badge:
        raise NotFoundError("Rozet bulunamadi.")
    return badge


async def _unique_slug(db: AsyncSession, name: str, exclude_id: int | None = None) -> str:
    base = slugify(name)
    slug = base
    i = 2
    while True:
        stmt = select(Badge.id).where(Badge.slug == slug)
        if exclude_id:
            stmt = stmt.where(Badge.id != exclude_id)
        if not (await db.execute(stmt)).first():
            return slug
        slug = f"{base}-{i}"
        i += 1


async def create(
    db: AsyncSession, data: BadgeCreate, image: UploadFile | None = None
) -> Badge:
    badge = Badge(
        name=data.name,
        slug=await _unique_slug(db, data.name),
        bg_color=data.bg_color,
        text_color=data.text_color,
        icon=data.icon or None,
        position=data.position,
        sort_order=data.sort_order,
    )
    if _has_upload(image):
        badge.image_url = await save_image(image, subdir="badges")
    db.add(badge)
    await db.commit()
    await db.refresh(badge)
    return badge


async def update(
    db: AsyncSession,
    badge_id: int,
    data: BadgeUpdate,
    image: UploadFile | None = None,
    remove_image: bool = False,
) -> Badge:
    badge = await get_by_id(db, badge_id)
    if data.name != badge.name:
        badge.slug = await _unique_slug(db, data.name, exclude_id=badge.id)
    badge.name = data.name
    badge.bg_color = data.bg_color
    badge.text_color = data.text_color
    badge.icon = data.icon or None
    badge.position = data.position
    badge.sort_order = data.sort_order
    badge.is_active = data.is_active
    # Yeni gorsel yuklendiyse onceliklidir; yoksa "kaldir" isaretliyse temizle.
    if _has_upload(image):
        badge.image_url = await save_image(image, subdir="badges")
    elif remove_image:
        badge.image_url = None
    await db.commit()
    await db.refresh(badge)
    return badge


async def soft_delete(db: AsyncSession, badge_id: int) -> None:
    badge = await get_by_id(db, badge_id)
    badge.is_active = False
    await db.commit()


async def hard_delete(db: AsyncSession, badge_id: int) -> None:
    # products iliskisini eager yukle: clear() hem product_badges satirlarini
    # siler hem de back_populates ile yuklu Product.badges koleksiyonlarini
    # senkron tutar (DB FK CASCADE pragma'sina bagli kalmadan).
    stmt = select(Badge).where(Badge.id == badge_id).options(selectinload(Badge.products))
    badge = (await db.execute(stmt)).scalar_one_or_none()
    if not badge:
        raise NotFoundError("Rozet bulunamadi.")
    badge.products.clear()
    await db.delete(badge)
    await db.commit()


async def resolve_for_assignment(db: AsyncSession, badge_ids: list[int]) -> list[Badge]:
    """Urune atanacak rozet nesnelerini getirir (yalnizca aktif rozetler)."""
    if not badge_ids:
        return []
    stmt = select(Badge).where(Badge.id.in_(badge_ids), Badge.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())
