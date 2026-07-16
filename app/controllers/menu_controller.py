"""Header menu is mantigi (CRUD + storefront menu uretimi).

Kategori CRUD'undan bagimsiz (CLAUDE.md Bolum 3). Menu ogeleri sunum config'i
oldugundan hard delete edilir (Bolum 6.3 soft-delete kurali urun/kategori
icindir); is_active hizli goster/gizle icindir.
"""
from __future__ import annotations

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError, NotFoundError
from app.models.menu_item import MenuItem
from app.schemas.menu import MenuItemCreate, MenuItemUpdate


async def list_all(db: AsyncSession) -> list[MenuItem]:
    result = await db.execute(
        select(MenuItem).order_by(MenuItem.sort_order, MenuItem.id)
    )
    return list(result.scalars().all())


async def get_by_id(db: AsyncSession, item_id: int) -> MenuItem:
    item = await db.get(MenuItem, item_id)
    if not item:
        raise NotFoundError("Menu ogesi bulunamadi.")
    return item


async def _validate_parent(
    db: AsyncSession, parent_id: int | None, *, exclude_id: int | None = None
) -> None:
    """Hiyerarsi 2 seviye: secilen ust oge top-level olmali, kendine baglanamaz,
    cocugu olan bir oge baska ogeye baglanamaz."""
    if parent_id is None:
        return
    if exclude_id is not None and parent_id == exclude_id:
        raise AppError("Bir menu ogesi kendisine baglanamaz.")
    parent = await db.get(MenuItem, parent_id)
    if not parent:
        raise AppError("Secilen ust menu ogesi bulunamadi.")
    if parent.parent_id is not None:
        raise AppError("Menu en fazla iki seviye olabilir; alt ogeye baglanamaz.")
    if exclude_id is not None:
        has_children = (
            await db.execute(
                select(MenuItem.id).where(MenuItem.parent_id == exclude_id).limit(1)
            )
        ).first()
        if has_children:
            raise AppError("Alt ogeleri olan bir menu ogesi baska ogeye baglanamaz.")


async def create(db: AsyncSession, data: MenuItemCreate) -> MenuItem:
    await _validate_parent(db, data.parent_id)
    item = MenuItem(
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


async def update(db: AsyncSession, item_id: int, data: MenuItemUpdate) -> MenuItem:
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
    await db.execute(sa_delete(MenuItem).where(MenuItem.parent_id == item_id))
    await db.delete(item)
    await db.commit()


def _item_url(item: MenuItem) -> str | None:
    """Aktif hedefe gore URL; hedef yok/pasifse None (oge atlanir, kirik link yok)."""
    if item.link_type == "category":
        cat = item.category
        if cat and cat.is_active:
            return f"/kategori/{cat.slug}"
    elif item.link_type == "page":
        page = item.page
        if page and page.is_active:
            return f"/sayfa/{page.slug}"
    elif item.link_type == "blog":
        # Blog listesine sabit link (hedef FK yok).
        return "/blog"
    return None


async def get_public_menu(db: AsyncSession) -> list[dict]:
    """Storefront header menusu: aktif ogeler, parent->children, cozulmus URL.

    Plain dict doner (template session disinda lazy-load yapmasin):
    [{"label", "url", "children": [{"label", "url"}, ...]}, ...]
    Linki ve cocugu olmayan oge atlanir; cocugu olan oge linki yoksa da dropdown
    basligi olarak gosterilir.
    """
    result = await db.execute(
        select(MenuItem)
        .where(MenuItem.is_active.is_(True))
        .order_by(MenuItem.sort_order, MenuItem.id)
        .options(selectinload(MenuItem.category), selectinload(MenuItem.page))
    )
    items = list(result.scalars().all())

    children_by_parent: dict[int, list[MenuItem]] = {}
    parents: list[MenuItem] = []
    for it in items:
        if it.parent_id is None:
            parents.append(it)
        else:
            children_by_parent.setdefault(it.parent_id, []).append(it)

    menu: list[dict] = []
    for p in parents:
        url = _item_url(p)
        children = [
            {"label": c.label, "url": curl}
            for c in children_by_parent.get(p.id, [])
            if (curl := _item_url(c))
        ]
        if url is None and not children:
            continue
        menu.append({"label": p.label, "url": url, "children": children})
    return menu
