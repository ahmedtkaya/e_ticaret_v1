"""Footer menu is mantigi (CRUD + storefront footer uretimi + seed).

Header menusunden ayri (CLAUDE.md Bolum 3): footer sutun-temelli; ust seviye
oge = sutun basligi (link_type='heading'), alt ogeler = linkler (page/category).
Footer ogeleri sunum config'i oldugundan hard delete edilir; is_active hizli
goster/gizle icindir. Storefront footer'i get_public_footer ile uretilir.
"""
from __future__ import annotations

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError, NotFoundError
from app.models.footer_menu_item import FooterMenuItem
from app.models.page import Page
from app.schemas.footer_menu import FooterMenuItemCreate, FooterMenuItemUpdate

# Bos footer'i onlemek icin seed edilen varsayilan "Kurumsal" sutunu; alt linkler
# varsayilan sistem sayfalarina (slug) baglanir. Bugunku footer davranisini korur.
DEFAULT_FOOTER_HEADING = "Kurumsal"
_DEFAULT_FOOTER_PAGE_SLUGS = ["hakkimizda", "iletisim", "mesafeli-satis-sozlesmesi"]


async def list_all(db: AsyncSession) -> list[FooterMenuItem]:
    result = await db.execute(
        select(FooterMenuItem).order_by(FooterMenuItem.sort_order, FooterMenuItem.id)
    )
    return list(result.scalars().all())


async def get_by_id(db: AsyncSession, item_id: int) -> FooterMenuItem:
    item = await db.get(FooterMenuItem, item_id)
    if not item:
        raise NotFoundError("Footer ogesi bulunamadi.")
    return item


async def _validate_parent(
    db: AsyncSession, parent_id: int | None, *, exclude_id: int | None = None
) -> None:
    """Hiyerarsi 2 seviye: secilen ust oge bir sutun basligi (top-level) olmali,
    kendine baglanamaz, cocugu olan bir oge baska ogeye baglanamaz."""
    if parent_id is None:
        return
    if exclude_id is not None and parent_id == exclude_id:
        raise AppError("Bir footer ogesi kendisine baglanamaz.")
    parent = await db.get(FooterMenuItem, parent_id)
    if not parent:
        raise AppError("Secilen sutun (baslik) bulunamadi.")
    if parent.parent_id is not None:
        raise AppError("Footer en fazla iki seviye olabilir; alt ogeye baglanamaz.")
    if exclude_id is not None:
        has_children = (
            await db.execute(
                select(FooterMenuItem.id)
                .where(FooterMenuItem.parent_id == exclude_id)
                .limit(1)
            )
        ).first()
        if has_children:
            raise AppError("Alt ogeleri olan bir sutun baska ogeye baglanamaz.")


async def create(db: AsyncSession, data: FooterMenuItemCreate) -> FooterMenuItem:
    await _validate_parent(db, data.parent_id)
    item = FooterMenuItem(
        label=data.label,
        link_type=data.link_type,
        category_id=data.category_id,
        page_id=data.page_id,
        parent_id=data.parent_id,
        sort_order=data.sort_order,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def update(
    db: AsyncSession, item_id: int, data: FooterMenuItemUpdate
) -> FooterMenuItem:
    item = await get_by_id(db, item_id)
    await _validate_parent(db, data.parent_id, exclude_id=item_id)
    item.label = data.label
    item.link_type = data.link_type
    item.category_id = data.category_id
    item.page_id = data.page_id
    item.parent_id = data.parent_id
    item.sort_order = data.sort_order
    item.is_active = data.is_active
    await db.commit()
    await db.refresh(item)
    return item


async def delete(db: AsyncSession, item_id: int) -> None:
    item = await get_by_id(db, item_id)
    # Alt ogeleri once acikca sil: hem Postgres FK CASCADE'iyle hem SQLite (FK
    # zorlamasiz) ile tutarli; passive_deletes ile flush'ta lazy-load yapilmaz.
    await db.execute(sa_delete(FooterMenuItem).where(FooterMenuItem.parent_id == item_id))
    await db.delete(item)
    await db.commit()


def _item_url(item: FooterMenuItem) -> str | None:
    """Aktif hedefe gore URL; baslik veya hedef yok/pasifse None (link atlanir)."""
    if item.link_type == "category":
        cat = item.category
        if cat and cat.is_active:
            return f"/kategori/{cat.slug}"
    elif item.link_type == "page":
        page = item.page
        if page and page.is_active:
            return f"/sayfa/{page.slug}"
    return None  # heading -> linki yok


async def get_public_footer(db: AsyncSession) -> list[dict]:
    """Storefront footer sutunlari: aktif ogeler, ust=baslik -> alt=linkler.

    Plain dict doner (template session disinda lazy-load yapmasin):
    [{"heading": str, "links": [{"label", "url"}, ...]}, ...]
    Linki cozulemeyen alt oge atlanir; hicbir linki olmayan sutun gosterilmez.
    """
    result = await db.execute(
        select(FooterMenuItem)
        .where(FooterMenuItem.is_active.is_(True))
        .order_by(FooterMenuItem.sort_order, FooterMenuItem.id)
        .options(
            selectinload(FooterMenuItem.category), selectinload(FooterMenuItem.page)
        )
    )
    items = list(result.scalars().all())

    children_by_parent: dict[int, list[FooterMenuItem]] = {}
    parents: list[FooterMenuItem] = []
    for it in items:
        if it.parent_id is None:
            parents.append(it)
        else:
            children_by_parent.setdefault(it.parent_id, []).append(it)

    columns: list[dict] = []
    for p in parents:
        links = [
            {"label": c.label, "url": curl}
            for c in children_by_parent.get(p.id, [])
            if (curl := _item_url(c))
        ]
        if not links:
            continue  # bos sutunu gosterme
        columns.append({"heading": p.label, "links": links})
    return columns


# --- Seed ---------------------------------------------------------------
async def ensure_default_footer(db: AsyncSession) -> None:
    """Bos footer'i onlemek icin varsayilan 'Kurumsal' sutununu kurar (idempotent).

    Mevcut footer yapilandirmasini ezmez: herhangi bir oge varsa hicbir sey yapmaz.
    Alt linkler varsayilan sistem sayfalarina (slug) baglanir; eksik sayfa atlanir.
    """
    existing = (await db.execute(select(FooterMenuItem.id).limit(1))).first()
    if existing:
        return
    heading = FooterMenuItem(
        label=DEFAULT_FOOTER_HEADING, link_type="heading", sort_order=10
    )
    db.add(heading)
    await db.flush()  # heading.id
    pages = {
        p.slug: p
        for p in (
            await db.execute(
                select(Page).where(Page.slug.in_(_DEFAULT_FOOTER_PAGE_SLUGS))
            )
        )
        .scalars()
        .all()
    }
    for i, slug in enumerate(_DEFAULT_FOOTER_PAGE_SLUGS, start=1):
        page = pages.get(slug)
        if not page:
            continue
        db.add(
            FooterMenuItem(
                label=page.title,
                link_type="page",
                page_id=page.id,
                parent_id=heading.id,
                sort_order=i * 10,
            )
        )
    await db.commit()
