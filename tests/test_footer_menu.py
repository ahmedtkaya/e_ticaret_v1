"""Footer menu (Site Yonetimi > Footer) testleri.

Footer sutun-temelli: ust seviye oge = sutun basligi (link_type='heading'),
alt ogeler kategoriye veya statik sayfaya baglanir (parent_id ile 2 seviye).
Storefront footer'i footer_menu_controller.get_public_footer ile uretilir
(pasif/silinmis hedefler atlanir, bos sutun gosterilmez). Harici URL yoktur.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.controllers import footer_menu_controller as fc
from app.controllers import page_controller
from app.core.exceptions import AppError
from app.models.category import Category
from app.models.page import Page
from app.schemas.footer_menu import FooterMenuItemCreate, FooterMenuItemUpdate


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


async def _heading(db, label="Kurumsal", sort_order=0):
    return await fc.create(
        db, FooterMenuItemCreate(label=label, link_type="heading", sort_order=sort_order)
    )


# --- Sema dogrulama ------------------------------------------------------
def test_schema_heading_clears_targets():
    # Baslik hedefsizdir: category_id/page_id temizlenir.
    data = FooterMenuItemCreate(label="Kurumsal", link_type="heading", category_id=1, page_id=2)
    assert data.category_id is None and data.page_id is None


def test_schema_heading_forbids_parent():
    with pytest.raises(ValidationError):
        FooterMenuItemCreate(label="Kurumsal", link_type="heading", parent_id=1)


def test_schema_category_requires_category_id():
    with pytest.raises(ValidationError):
        FooterMenuItemCreate(label="X", link_type="category", parent_id=1)


def test_schema_page_requires_page_id():
    with pytest.raises(ValidationError):
        FooterMenuItemCreate(label="X", link_type="page", parent_id=1)


def test_schema_link_requires_parent():
    # Link bir sutuna (baslik) baglanmali.
    with pytest.raises(ValidationError):
        FooterMenuItemCreate(label="X", link_type="page", page_id=1)


def test_schema_clears_unused_target():
    data = FooterMenuItemCreate(
        label="X", link_type="category", category_id=1, page_id=9, parent_id=1
    )
    assert data.page_id is None


# --- get_public_footer ---------------------------------------------------
async def test_public_footer_builds_columns(db):
    cat = await _category(db)
    page = await _page(db)
    heading = await _heading(db, label="Kurumsal")
    await fc.create(
        db,
        FooterMenuItemCreate(
            label="Hakkimizda", link_type="page", page_id=page.id, parent_id=heading.id, sort_order=1
        ),
    )
    await fc.create(
        db,
        FooterMenuItemCreate(
            label="Elektronik", link_type="category", category_id=cat.id, parent_id=heading.id, sort_order=2
        ),
    )

    footer = await fc.get_public_footer(db)
    assert len(footer) == 1
    assert footer[0]["heading"] == "Kurumsal"
    assert [link["url"] for link in footer[0]["links"]] == [
        "/sayfa/hakkimizda",
        "/kategori/elektronik",
    ]


async def test_public_footer_skips_inactive_target(db):
    page = await _page(db, active=False)
    heading = await _heading(db)
    await fc.create(
        db,
        FooterMenuItemCreate(
            label="Gizli", link_type="page", page_id=page.id, parent_id=heading.id
        ),
    )
    # Tek link pasif hedefe baglandi -> link dusulur -> sutun bos -> atlanir.
    assert await fc.get_public_footer(db) == []


async def test_public_footer_skips_inactive_item(db):
    page = await _page(db)
    heading = await _heading(db)
    child = await fc.create(
        db,
        FooterMenuItemCreate(
            label="Hakkimizda", link_type="page", page_id=page.id, parent_id=heading.id
        ),
    )
    await fc.update(
        db,
        child.id,
        FooterMenuItemUpdate(
            label="Hakkimizda",
            link_type="page",
            page_id=page.id,
            parent_id=heading.id,
            is_active=False,
        ),
    )
    assert await fc.get_public_footer(db) == []


async def test_public_footer_empty_column_omitted(db):
    # Linki olmayan sutun basligi footer'da gosterilmez.
    await _heading(db, label="Bos Sutun")
    assert await fc.get_public_footer(db) == []


# --- Hiyerarsi kurallari -------------------------------------------------
async def test_cannot_nest_three_levels(db):
    page = await _page(db)
    cat = await _category(db)
    heading = await _heading(db)
    child = await fc.create(
        db,
        FooterMenuItemCreate(
            label="Hakkimizda", link_type="page", page_id=page.id, parent_id=heading.id
        ),
    )
    # 'child' bir alt ogedir; ona baglanmaya calismak 3. seviye -> hata.
    with pytest.raises(AppError):
        await fc.create(
            db,
            FooterMenuItemCreate(
                label="C", link_type="category", category_id=cat.id, parent_id=child.id
            ),
        )


async def test_delete_cascades_children(db):
    page = await _page(db)
    heading = await _heading(db)
    await fc.create(
        db,
        FooterMenuItemCreate(
            label="Hakkimizda", link_type="page", page_id=page.id, parent_id=heading.id
        ),
    )
    await fc.delete(db, heading.id)
    assert await fc.list_all(db) == []


# --- Seed (ensure_default_footer) ----------------------------------------
async def test_ensure_default_footer_idempotent(db):
    await page_controller.ensure_default_pages(db)
    await fc.ensure_default_footer(db)
    await fc.ensure_default_footer(db)  # ikinci cagri no-op olmali

    items = await fc.list_all(db)
    headings = [i for i in items if i.link_type == "heading"]
    children = [i for i in items if i.parent_id is not None]
    assert len(headings) == 1 and headings[0].label == "Kurumsal"
    assert len(children) == 3  # hakkimizda, iletisim, mesafeli-satis-sozlesmesi


async def test_ensure_default_footer_reproduces_pages(db):
    await page_controller.ensure_default_pages(db)
    await fc.ensure_default_footer(db)

    footer = await fc.get_public_footer(db)
    assert len(footer) == 1
    assert footer[0]["heading"] == "Kurumsal"
    assert [link["url"] for link in footer[0]["links"]] == [
        "/sayfa/hakkimizda",
        "/sayfa/iletisim",
        "/sayfa/mesafeli-satis-sozlesmesi",
    ]
