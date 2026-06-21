"""Header menu (Site Yonetimi > Header) testleri.

Menu kategorilerden bagimsiz; her oge kategoriye veya statik sayfaya baglanir,
parent_id ile 2 seviye dropdown. Storefront menusu menu_controller.get_public_menu
ile uretilir (pasif/silinmis hedefler atlanir).
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.controllers import menu_controller as mc
from app.core.exceptions import AppError
from app.models.category import Category
from app.models.page import Page
from app.schemas.menu import MenuItemCreate, MenuItemUpdate


async def _category(db, name="Elektronik", slug="elektronik", active=True):
    c = Category(name=name, slug=slug, is_active=active)
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _page(db, slug="hakkimizda", title="Hakkimizda", active=True):
    p = Page(slug=slug, title=title, content="", is_active=active)
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


# --- Sema dogrulama ------------------------------------------------------
def test_schema_category_requires_category_id():
    with pytest.raises(ValidationError):
        MenuItemCreate(label="X", link_type="category")


def test_schema_page_requires_page_id():
    with pytest.raises(ValidationError):
        MenuItemCreate(label="X", link_type="page")


def test_schema_clears_unused_target():
    # link_type=category ise page_id temizlenir (tek dogruluk).
    data = MenuItemCreate(label="X", link_type="category", category_id=1, page_id=9)
    assert data.page_id is None


# --- get_public_menu -----------------------------------------------------
async def test_public_menu_resolves_urls(db):
    cat = await _category(db)
    page = await _page(db)
    await mc.create(db, MenuItemCreate(label="Elektronik", link_type="category", category_id=cat.id, sort_order=0))
    await mc.create(db, MenuItemCreate(label="Hakkimizda", link_type="page", page_id=page.id, sort_order=1))

    menu = await mc.get_public_menu(db)
    assert [m["url"] for m in menu] == ["/kategori/elektronik", "/sayfa/hakkimizda"]
    assert menu[0]["children"] == []


async def test_public_menu_groups_children(db):
    cat = await _category(db)
    sub = await _category(db, name="Telefon", slug="telefon")
    parent = await mc.create(
        db, MenuItemCreate(label="Elektronik", link_type="category", category_id=cat.id)
    )
    await mc.create(
        db,
        MenuItemCreate(label="Telefonlar", link_type="category", category_id=sub.id, parent_id=parent.id),
    )

    menu = await mc.get_public_menu(db)
    assert len(menu) == 1
    assert menu[0]["label"] == "Elektronik"
    assert [c["url"] for c in menu[0]["children"]] == ["/kategori/telefon"]


async def test_public_menu_skips_inactive_target(db):
    cat = await _category(db, active=False)
    await mc.create(db, MenuItemCreate(label="Gizli", link_type="category", category_id=cat.id))
    assert await mc.get_public_menu(db) == []


async def test_public_menu_skips_inactive_item(db):
    cat = await _category(db)
    item = await mc.create(db, MenuItemCreate(label="Elektronik", link_type="category", category_id=cat.id))
    await mc.update(
        db, item.id, MenuItemUpdate(label="Elektronik", link_type="category", category_id=cat.id, is_active=False)
    )
    assert await mc.get_public_menu(db) == []


# --- Hiyerarsi kurallari -------------------------------------------------
async def test_cannot_nest_three_levels(db):
    cat = await _category(db)
    sub = await _category(db, name="Telefon", slug="telefon")
    leaf = await _category(db, name="Akilli", slug="akilli")
    parent = await mc.create(db, MenuItemCreate(label="A", link_type="category", category_id=cat.id))
    child = await mc.create(
        db, MenuItemCreate(label="B", link_type="category", category_id=sub.id, parent_id=parent.id)
    )
    # 'child' bir alt ogedir; ona baglanmaya calismak 3. seviye -> hata.
    with pytest.raises(AppError):
        await mc.create(
            db, MenuItemCreate(label="C", link_type="category", category_id=leaf.id, parent_id=child.id)
        )


async def test_delete_cascades_children(db):
    cat = await _category(db)
    sub = await _category(db, name="Telefon", slug="telefon")
    parent = await mc.create(db, MenuItemCreate(label="A", link_type="category", category_id=cat.id))
    await mc.create(
        db, MenuItemCreate(label="B", link_type="category", category_id=sub.id, parent_id=parent.id)
    )
    await mc.delete(db, parent.id)
    assert await mc.list_all(db) == []
