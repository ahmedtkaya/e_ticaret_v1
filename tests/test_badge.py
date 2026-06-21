"""Rozet (badge) testleri: CRUD, slug benzersizligi, urune atama."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.controllers import badge_controller as bc
from app.controllers import product_controller as pc
from app.models.product import Product
from app.schemas.badge import BadgeCreate, BadgeUpdate
from app.schemas.product import ProductCreate, ProductUpdate


async def _make_badge(db, name="Yeni", **kw):
    data = BadgeCreate(name=name, **kw)
    return await bc.create(db, data)


async def _make_product(db, name="Urun", price="100.00"):
    data = ProductCreate(name=name, price=Decimal(price), stock=5)
    return await pc.create(db, data)


async def test_create_badge_defaults(db):
    badge = await _make_badge(db, "Cok Satan")
    assert badge.id is not None
    assert badge.slug == "cok-satan"
    assert badge.bg_color == "#0d6efd"
    assert badge.text_color == "#ffffff"
    assert badge.position == "start"
    assert badge.is_active is True


async def test_badge_slug_is_unique(db):
    b1 = await _make_badge(db, "Indirimde")
    b2 = await _make_badge(db, "Indirimde")
    assert b1.slug != b2.slug
    assert b2.slug == "indirimde-2"


async def test_invalid_hex_color_rejected(db):
    with pytest.raises(Exception):
        BadgeCreate(name="Hatali", bg_color="kirmizi")


async def test_update_badge(db):
    badge = await _make_badge(db, "Yeni")
    data = BadgeUpdate(
        name="Yepyeni",
        bg_color="#ff0000",
        text_color="#000000",
        icon="bi-star-fill",
        position="end",
        sort_order=3,
        is_active=False,
    )
    updated = await bc.update(db, badge.id, data)
    assert updated.name == "Yepyeni"
    assert updated.slug == "yepyeni"
    assert updated.bg_color == "#ff0000"
    assert updated.icon == "bi-star-fill"
    assert updated.position == "end"
    assert updated.is_active is False


async def test_update_without_upload_keeps_image(db):
    # Gorseli olan bir rozet; dosya yuklenmeden ve remove_image=False guncellenince
    # mevcut gorsel korunur.
    badge = await _make_badge(db, "Gorselli")
    badge.image_url = "/static/uploads/badges/tasarim.png"
    await db.commit()
    data = BadgeUpdate(name="Gorselli", position="start", sort_order=0, is_active=True)
    updated = await bc.update(db, badge.id, data)
    assert updated.image_url == "/static/uploads/badges/tasarim.png"


async def test_update_remove_image_clears_url(db):
    badge = await _make_badge(db, "Gorselli2")
    badge.image_url = "/static/uploads/badges/tasarim.png"
    await db.commit()
    data = BadgeUpdate(name="Gorselli2", position="start", sort_order=0, is_active=True)
    updated = await bc.update(db, badge.id, data, remove_image=True)
    assert updated.image_url is None


async def test_soft_delete_badge(db):
    badge = await _make_badge(db, "Gecici")
    await bc.soft_delete(db, badge.id)
    again = await bc.get_by_id(db, badge.id)
    assert again.is_active is False
    # only_active listede gozukmemeli
    actives = await bc.list_all(db, only_active=True)
    assert badge.id not in [b.id for b in actives]


async def test_hard_delete_badge_removes_associations(db):
    badge = await _make_badge(db, "Silinecek")
    product = await _make_product(db, "Atamali")
    await pc.update(
        db,
        product.id,
        ProductUpdate(name="Atamali", price=Decimal("100.00"), stock=5),
        badge_ids=[badge.id],
    )
    await bc.hard_delete(db, badge.id)
    fresh = await pc.get_for_admin(db, product.id)
    assert fresh.badges == []


async def test_assign_badges_to_product_on_create(db):
    b1 = await _make_badge(db, "Yeni")
    b2 = await _make_badge(db, "Populer")
    data = ProductCreate(name="Rozetli Urun", price=Decimal("50.00"), stock=2)
    product = await pc.create(db, data, badge_ids=[b1.id, b2.id])
    fresh = await pc.get_for_admin(db, product.id)
    assert {b.id for b in fresh.badges} == {b1.id, b2.id}


async def test_update_replaces_badges_and_skips_inactive(db):
    active = await _make_badge(db, "Aktif Rozet")
    inactive = await _make_badge(db, "Pasif Rozet")
    await bc.soft_delete(db, inactive.id)

    product = await _make_product(db, "Guncellenecek")
    # Pasif rozet atanmaya calisilsa bile yok sayilir.
    await pc.update(
        db,
        product.id,
        ProductUpdate(name="Guncellenecek", price=Decimal("100.00"), stock=5),
        badge_ids=[active.id, inactive.id],
    )
    fresh = await pc.get_for_admin(db, product.id)
    assert {b.id for b in fresh.badges} == {active.id}

    # Bos liste ile guncelleme tum rozetleri kaldirir.
    await pc.update(
        db,
        product.id,
        ProductUpdate(name="Guncellenecek", price=Decimal("100.00"), stock=5),
        badge_ids=[],
    )
    fresh2 = await pc.get_for_admin(db, product.id)
    assert fresh2.badges == []
