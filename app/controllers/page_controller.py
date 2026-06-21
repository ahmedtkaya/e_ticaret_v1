"""Statik icerik sayfalari (Hakkimizda / Iletisim / Mesafeli Satis...) is mantigi.

Storefront tarafi okuma (footer link'leri + /sayfa/{slug}); admin tarafi CRUD
(Site Yonetimi). Varsayilan sayfalar slug bazinda idempotent olusturulur
(CLAUDE.md Bolum 3 kalip, Bolum 6.3 soft delete).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, NotFoundError
from app.core.utils import slugify
from app.models.page import Page

# Footer 'Kurumsal' altindaki varsayilan sayfalar. slug -> sistem sayfasi
# (silinemez, yalnizca metni duzenlenir / pasiflestirilir). sort_order ile sira.
DEFAULT_PAGES: list[dict] = [
    {
        "slug": "hakkimizda",
        "title": "Hakkimizda",
        "sort_order": 10,
        "content": (
            "Magazamiza hos geldiniz. Musterilerimize guvenli ve keyifli bir "
            "alisveris deneyimi sunmak icin calisiyoruz.\n\n"
            "Bu metni Admin > Site Yonetimi ekranindan duzenleyebilirsiniz."
        ),
    },
    {
        "slug": "iletisim",
        "title": "Iletisim",
        "sort_order": 20,
        "content": (
            "Bize asagidaki kanallardan ulasabilirsiniz:\n\n"
            "E-posta: info@example.com\n"
            "Telefon: +90 000 000 00 00\n"
            "Adres: Ornek Mah. Ornek Cad. No:1, Istanbul\n\n"
            "Bu bilgileri Admin > Site Yonetimi ekranindan guncelleyebilirsiniz."
        ),
    },
    {
        "slug": "mesafeli-satis-sozlesmesi",
        "title": "Mesafeli Satis Sozlesmesi",
        "sort_order": 30,
        "content": (
            "1. TARAFLAR\n"
            "Isbu sozlesme, asagida bilgileri yer alan Satici ile Alici arasinda "
            "akdedilmistir.\n\n"
            "2. KONU\n"
            "Isbu sozlesmenin konusu, Alici'nin elektronik ortamda siparis verdigi "
            "urun/hizmetin satisi ve teslimi ile ilgili tarafarin hak ve "
            "yukumluluklerinin belirlenmesidir.\n\n"
            "3. CAYMA HAKKI\n"
            "Alici, teslim tarihinden itibaren 14 (on dort) gun icinde cayma "
            "hakkini kullanabilir.\n\n"
            "Bu metni Admin > Site Yonetimi ekranindan duzenleyiniz."
        ),
    },
]

_DEFAULT_SLUGS = {p["slug"] for p in DEFAULT_PAGES}


def is_system_slug(slug: str) -> bool:
    """Varsayilan (silinemez) sayfa mi?"""
    return slug in _DEFAULT_SLUGS


# --- Seed ---------------------------------------------------------------
async def ensure_default_pages(db: AsyncSession) -> None:
    """Eksik varsayilan sayfalari olusturur (idempotent). Mevcut metni ezmez."""
    existing = set(
        (await db.execute(select(Page.slug))).scalars().all()
    )
    created = False
    for spec in DEFAULT_PAGES:
        if spec["slug"] in existing:
            continue
        db.add(
            Page(
                slug=spec["slug"],
                title=spec["title"],
                content=spec["content"],
                sort_order=spec["sort_order"],
            )
        )
        created = True
    if created:
        await db.commit()


# --- Storefront (okuma) -------------------------------------------------
async def footer_links(db: AsyncSession) -> list[Page]:
    """Footer 'Kurumsal' altinda gosterilecek aktif sayfalar."""
    stmt = (
        select(Page)
        .where(Page.is_active.is_(True))
        .order_by(Page.sort_order, Page.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_active_by_slug(db: AsyncSession, slug: str) -> Page:
    """Storefront /sayfa/{slug}: yalnizca aktif sayfa; yoksa 404."""
    result = await db.execute(
        select(Page).where(Page.slug == slug, Page.is_active.is_(True))
    )
    page = result.scalar_one_or_none()
    if not page:
        raise NotFoundError("Sayfa bulunamadi.")
    return page


# --- Admin (CRUD) -------------------------------------------------------
async def list_all(db: AsyncSession) -> list[Page]:
    stmt = select(Page).order_by(Page.sort_order, Page.id)
    return list((await db.execute(stmt)).scalars().all())


async def get_by_id(db: AsyncSession, page_id: int) -> Page:
    page = await db.get(Page, page_id)
    if not page:
        raise NotFoundError("Sayfa bulunamadi.")
    return page


async def _unique_slug(db: AsyncSession, base: str, exclude_id: int | None = None) -> str:
    base_slug = slugify(base)
    slug = base_slug
    i = 2
    while True:
        stmt = select(Page.id).where(Page.slug == slug)
        if exclude_id:
            stmt = stmt.where(Page.id != exclude_id)
        exists = (await db.execute(stmt)).first()
        if not exists:
            return slug
        slug = f"{base_slug}-{i}"
        i += 1


async def create(
    db: AsyncSession, *, title: str, content: str, sort_order: int = 0, is_active: bool = True
) -> Page:
    title = (title or "").strip()
    if not title:
        raise AppError("Baslik zorunludur.")
    page = Page(
        slug=await _unique_slug(db, title),
        title=title,
        content=content or "",
        sort_order=sort_order,
        is_active=is_active,
    )
    db.add(page)
    await db.commit()
    await db.refresh(page)
    return page


async def update(
    db: AsyncSession,
    page_id: int,
    *,
    title: str,
    content: str,
    sort_order: int,
    is_active: bool,
) -> Page:
    page = await get_by_id(db, page_id)
    title = (title or "").strip()
    if not title:
        raise AppError("Baslik zorunludur.")
    page.title = title
    page.content = content or ""
    page.sort_order = sort_order
    page.is_active = is_active
    # Sistem (varsayilan) sayfalarin slug'i sabit kalir; ozel sayfalarda
    # baslik degisince slug yeniden uretilir.
    if not is_system_slug(page.slug):
        page.slug = await _unique_slug(db, title, exclude_id=page.id)
    await db.commit()
    await db.refresh(page)
    return page


async def toggle_active(db: AsyncSession, page_id: int) -> None:
    page = await get_by_id(db, page_id)
    page.is_active = not page.is_active
    await db.commit()


async def delete(db: AsyncSession, page_id: int) -> None:
    """Ozel sayfayi siler. Varsayilan (sistem) sayfalar silinemez; pasiflestirin."""
    page = await get_by_id(db, page_id)
    if is_system_slug(page.slug):
        raise AppError("Varsayilan sayfalar silinemez; pasiflestirebilirsiniz.")
    await db.delete(page)
    await db.commit()
