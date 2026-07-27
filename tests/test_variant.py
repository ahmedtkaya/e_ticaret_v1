"""Urun varyant testleri: stok (varyant bazli), zorunluluk, fiyatlama, siparis stok."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.controllers import (
    cart_controller,
    discount_controller as dc,
    order_controller,
    variant_controller as vc,
)
from app.core.exceptions import AppError
from app.models.discount import DiscountType, ProductDiscount
from app.models.order import OrderStatus
from app.models.product import Product
from app.models.user import User
from app.schemas.variant import (
    ProductVariantCreate,
    VariantAttributeCreate,
    VariantValueCreate,
)

_counter = {"n": 0}


async def _product(db, price="100.00", stock=0) -> Product:
    _counter["n"] += 1
    p = Product(name="Tisort", slug=f"tisort-{_counter['n']}", price=Decimal(price), stock=stock)
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


async def _attribute(db, name, values):
    attr = await vc.create_attribute(db, VariantAttributeCreate(name=name))
    vals = []
    for v in values:
        vals.append(await vc.create_value(db, VariantValueCreate(attribute_id=attr.id, value=v)))
    return attr, vals


async def _user(db) -> User:
    u = User(email=f"v{_counter['n']}@test.com", password_hash="x")
    db.add(u)
    await db.flush()
    return u


# --- Katalog / kombinasyon dogrulama -------------------------------------
async def test_duplicate_combination_rejected(db):
    p = await _product(db)
    _, (red, _blue) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    _, (m, _l) = await _attribute(db, "Olcu", ["M", "L"])

    await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id, m.id], stock=5))
    with pytest.raises(AppError):
        await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id, m.id], stock=3))


async def test_two_values_same_attribute_rejected(db):
    p = await _product(db)
    _, (red, blue) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    with pytest.raises(AppError):
        await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id, blue.id], stock=1))


# --- Sepet: varyant stogu + zorunluluk -----------------------------------
async def test_add_item_uses_variant_stock(db):
    p = await _product(db, "100.00", stock=0)  # urun stogu 0, varyant stogu 3
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    v = await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id], stock=3))

    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="g-vs")
    cart = await cart_controller.add_item(db, cart, p.id, 2, variant_id=v.id)
    assert await cart_controller.item_count(cart) == 2

    with pytest.raises(AppError):  # 2 + 2 = 4 > 3
        await cart_controller.add_item(db, cart, p.id, 2, variant_id=v.id)


async def test_variant_required_when_product_has_variants(db):
    p = await _product(db, "100.00", stock=10)
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id], stock=5))

    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="g-req")
    with pytest.raises(AppError):
        await cart_controller.add_item(db, cart, p.id, 1)  # variant_id yok


async def test_different_variants_separate_lines_same_merges(db):
    p = await _product(db)
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    _, (m, l) = await _attribute(db, "Olcu", ["M", "L"])
    v1 = await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id, m.id], stock=10))
    v2 = await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id, l.id], stock=10))

    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="g-merge")
    cart = await cart_controller.add_item(db, cart, p.id, 1, variant_id=v1.id)
    cart = await cart_controller.add_item(db, cart, p.id, 1, variant_id=v2.id)
    assert len(cart.items) == 2  # farkli varyant -> ayri kalem

    cart = await cart_controller.add_item(db, cart, p.id, 1, variant_id=v1.id)
    assert len(cart.items) == 2  # ayni varyant -> birlesir
    assert await cart_controller.item_count(cart) == 3


# --- Fiyatlama: price_diff (indirimli/indirimsiz) ------------------------
async def test_calculate_applies_price_diff(db):
    p = await _product(db, "100.00")
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    v = await vc.add_variant(
        db, p.id, ProductVariantCreate(value_ids=[red.id], stock=10, price_diff=Decimal("50"))
    )

    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="g-price")
    cart = await cart_controller.add_item(db, cart, p.id, 2, variant_id=v.id)

    calc = await dc.calculate(db, cart)
    line = calc.lines[0]
    assert line.unit_price == Decimal("150.00")
    assert line.original_unit_price == Decimal("150.00")
    assert line.line_total == Decimal("300.00")


async def test_calculate_discount_then_price_diff(db):
    p = await _product(db, "100.00")
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    v = await vc.add_variant(
        db, p.id, ProductVariantCreate(value_ids=[red.id], stock=10, price_diff=Decimal("50"))
    )
    db.add(ProductDiscount(product_id=p.id, discount_type=DiscountType.percent, value=Decimal("10")))
    await db.commit()

    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="g-disc")
    cart = await cart_controller.add_item(db, cart, p.id, 1, variant_id=v.id)

    calc = await dc.calculate(db, cart)
    line = calc.lines[0]
    # Indirim temel fiyata: 100 -> 90; sonra varyant farki +50 = 140
    assert line.unit_price == Decimal("140.00")
    assert line.original_unit_price == Decimal("150.00")


# --- Siparis: varyant stok dusumu (odeme onayinda) -----------------------
async def test_create_paid_order_decrements_variant_stock(db):
    p = await _product(db, "100.00", stock=99)  # urun stogu degismemeli
    _, (red, _b) = await _attribute(db, "Renk", ["Kirmizi", "Mavi"])
    v = await vc.add_variant(db, p.id, ProductVariantCreate(value_ids=[red.id], stock=5))

    user = await _user(db)
    cart = await cart_controller.get_or_create_cart(db, user=user, session_id=None)
    cart = await cart_controller.add_item(db, cart, p.id, 2, variant_id=v.id)
    calc = await dc.calculate(db, cart)

    draft = order_controller.build_draft(user=user, calc=calc, billing={}, shipping={})
    assert draft["items"][0]["variant_id"] == v.id
    assert draft["items"][0]["variant_label"]  # snapshot dolu

    # Taslak asamasinda DB'ye siparis yazilmaz, stok da dusmez.
    await db.refresh(v)
    assert v.stock == 5

    order = await order_controller.create_paid_order(db, draft)
    await db.commit()
    assert order.status == OrderStatus.paid
    assert order.items[0].variant_id == v.id
    assert order.items[0].variant_label

    await db.refresh(v)
    await db.refresh(p)
    assert v.stock == 3  # 5 - 2
    assert p.stock == 99  # urun stogu degismedi
