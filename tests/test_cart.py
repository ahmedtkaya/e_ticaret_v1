"""Sepet is mantigi testleri."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.controllers import cart_controller
from app.core.exceptions import AppError
from app.models.product import Product


async def _product(db, stock=5):
    p = Product(name="Sneaker", slug="sneaker", price=Decimal("199.90"), stock=stock)
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


async def test_add_item_and_count(db):
    p = await _product(db)
    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="guest-1")
    cart = await cart_controller.add_item(db, cart, p.id, 2)
    assert await cart_controller.item_count(cart) == 2

    # ayni urunu tekrar ekle -> miktar birikir
    cart = await cart_controller.add_item(db, cart, p.id, 1)
    assert await cart_controller.item_count(cart) == 3


async def test_add_item_exceeds_stock(db):
    p = await _product(db, stock=2)
    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="guest-2")
    with pytest.raises(AppError):
        await cart_controller.add_item(db, cart, p.id, 5)


async def test_update_quantity_zero_removes(db):
    p = await _product(db)
    cart = await cart_controller.get_or_create_cart(db, user=None, session_id="guest-3")
    cart = await cart_controller.add_item(db, cart, p.id, 2)
    item_id = cart.items[0].id
    cart = await cart_controller.update_quantity(db, cart, item_id, 0)
    assert await cart_controller.item_count(cart) == 0
