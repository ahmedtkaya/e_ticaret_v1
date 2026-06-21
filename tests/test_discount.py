"""Indirim motoru testleri (tek dogruluk kaynagi)."""
from __future__ import annotations

from decimal import Decimal

from app.controllers import discount_controller as dc
from app.models.cart import Cart, CartItem, CartStatus
from app.models.category import Category
from app.models.discount import (
    CartDiscount,
    CartDiscountType,
    DiscountType,
    ProductDiscount,
)
from app.models.product import Product


# --- Pure helpers --------------------------------------------------------
def test_apply_percent_discount():
    d = ProductDiscount(discount_type=DiscountType.percent, value=Decimal("20"))
    assert dc._apply_product_discount(Decimal("100.00"), d) == Decimal("80.00")


def test_apply_fixed_discount_not_below_zero():
    d = ProductDiscount(discount_type=DiscountType.fixed, value=Decimal("150"))
    assert dc._apply_product_discount(Decimal("100.00"), d) == Decimal("0.00")


def test_coupon_amount_respects_max_cap():
    coupon = CartDiscount(
        discount_type=CartDiscountType.percent, value=Decimal("50"), max_discount=Decimal("30")
    )
    # %50 of 200 = 100, ama tavan 30
    assert dc._coupon_discount_amount(coupon, Decimal("200.00")) == Decimal("30.00")


def test_coupon_fixed_not_exceeding_subtotal():
    coupon = CartDiscount(discount_type=CartDiscountType.fixed, value=Decimal("500"))
    assert dc._coupon_discount_amount(coupon, Decimal("120.00")) == Decimal("120.00")


# --- DB-backed -----------------------------------------------------------
async def _make_product(db, price, stock=10, category_id=None):
    p = Product(name="Test", slug=f"test-{price}", price=Decimal(price), stock=stock, category_id=category_id)
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


async def test_attach_product_discount(db):
    p = await _make_product(db, "100.00")
    db.add(ProductDiscount(product_id=p.id, discount_type=DiscountType.percent, value=Decimal("25")))
    await db.commit()

    await dc.attach_discount_info(db, [p])
    assert p.discount_info.has_discount is True
    assert p.discount_info.final_price == Decimal("75.00")
    assert p.discount_info.percent_off == 25


async def test_category_discount_applies(db):
    cat = Category(name="Ayakkabi", slug="ayakkabi")
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    p = await _make_product(db, "200.00", category_id=cat.id)
    db.add(ProductDiscount(category_id=cat.id, discount_type=DiscountType.fixed, value=Decimal("50")))
    await db.commit()

    await dc.attach_discount_info(db, [p])
    assert p.discount_info.final_price == Decimal("150.00")


async def test_calculate_with_coupon(db):
    p1 = await _make_product(db, "100.00")
    p2 = await _make_product(db, "50.00")
    cart = Cart(status=CartStatus.active)
    db.add(cart)
    await db.commit()
    await db.refresh(cart)
    db.add_all([
        CartItem(cart_id=cart.id, product_id=p1.id, quantity=2, unit_price=p1.price),
        CartItem(cart_id=cart.id, product_id=p2.id, quantity=1, unit_price=p2.price),
    ])
    db.add(CartDiscount(code="INDIRIM10", discount_type=CartDiscountType.percent, value=Decimal("10")))
    await db.commit()

    # Cart'i item+product ile yeniden yukle
    from app.controllers import cart_controller
    loaded = await cart_controller.get_cart(db, user=None, session_id=None) or cart
    # session_id None oldugu icin get_cart bulamaz; dogrudan calculate icin items lazy yukle
    await db.refresh(cart, attribute_names=["items"])
    for it in cart.items:
        await db.refresh(it, attribute_names=["product"])

    calc = await dc.calculate(db, cart, coupon_code="INDIRIM10")
    assert calc.subtotal == Decimal("250.00")  # 2*100 + 50
    assert calc.coupon_discount == Decimal("25.00")  # %10
    assert calc.total == Decimal("225.00")
