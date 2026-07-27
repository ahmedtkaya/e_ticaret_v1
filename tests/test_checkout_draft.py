"""Siparis, odeme tamamlanmadan DB'ye yazilmaz (CLAUDE.md Bolum 5.1).

Odeme baslarken yalnizca `payments.draft` snapshot'i olusur; `orders` tablosuna
kayit ancak iyzico paymentStatus == SUCCESS donunce girer.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app.controllers import cart_controller
from app.controllers import discount_controller as dc
from app.controllers import order_controller as oc
from app.controllers import payment_controller as pc
from app.models.cart import CartStatus
from app.models.order import Order, OrderStatus
from app.models.payment import Payment, PaymentStatus
from app.models.product import Product
from app.models.user import User


async def _setup(db, *, stock: int = 10, quantity: int = 2):
    user = User(email="alici@test.com", password_hash="x")
    product = Product(name="Tisort", slug="tisort", price=Decimal("100.00"), stock=stock)
    db.add_all([user, product])
    await db.commit()

    cart = await cart_controller.get_or_create_cart(db, user=user, session_id=None)
    cart = await cart_controller.add_item(db, cart, product.id, quantity)
    calc = await dc.calculate(db, cart)
    draft = oc.build_draft(user=user, calc=calc, billing={"city": "Ankara"}, shipping={"city": "Ankara"})

    payment = Payment(
        order_id=None,
        user_id=user.id,
        draft=draft,
        provider="iyzico",
        conversation_id="conv-1",
        token="tok-1",
        status=PaymentStatus.initialized,
    )
    db.add(payment)
    await db.commit()
    return user, product, cart, payment


async def _order_count(db) -> int:
    return (await db.execute(select(func.count()).select_from(Order))).scalar_one()


async def test_draft_asamasinda_siparis_olusmaz(db):
    _user, product, cart, payment = await _setup(db)

    assert await _order_count(db) == 0
    assert payment.order_id is None
    assert payment.draft["total"] == "200.00"
    await db.refresh(product)
    assert product.stock == 10  # stok dusmedi
    await db.refresh(cart)
    assert cart.status == CartStatus.active  # sepet hala aktif


async def test_basarisiz_odeme_siparis_yazmaz(db):
    _user, product, cart, payment = await _setup(db)

    order, success = await pc.finalize(db, payment, {"paymentStatus": "FAILURE", "errorMessage": "Yetersiz bakiye"})

    assert success is False
    assert order is None
    assert await _order_count(db) == 0
    assert payment.status == PaymentStatus.failure
    assert payment.order_id is None
    await db.refresh(product)
    assert product.stock == 10
    await db.refresh(cart)
    assert cart.status == CartStatus.active


async def test_basarili_odeme_siparisi_olusturur(db):
    user, product, cart, payment = await _setup(db)
    ref = payment.draft["items"][0]["ref"]

    order, success = await pc.finalize(
        db,
        payment,
        {
            "paymentStatus": "SUCCESS",
            "paymentId": "p-1",
            "paidPrice": "200.00",
            "itemTransactions": [{"itemId": ref, "paymentTransactionId": "tx-1"}],
        },
    )

    assert success is True
    assert await _order_count(db) == 1
    assert order.status == OrderStatus.paid
    assert order.order_number == payment.draft["order_number"]
    assert order.user_id == user.id
    assert order.total == Decimal("200.00")
    assert order.shipping_address == {"city": "Ankara"}
    # Iade icin kirilim ID'si saklanmali (Bolum 5.6)
    assert order.items[0].iyzico_payment_transaction_id == "tx-1"

    assert payment.order_id == order.id
    assert payment.status == PaymentStatus.success
    await db.refresh(product)
    assert product.stock == 8  # 10 - 2
    await db.refresh(cart)
    assert cart.status == CartStatus.converted


async def test_finalize_idempotent(db):
    _user, product, _cart, payment = await _setup(db)
    detail = {"paymentStatus": "SUCCESS", "paymentId": "p-1", "paidPrice": "200.00"}

    first, _ = await pc.finalize(db, payment, detail)
    second, success = await pc.finalize(db, payment, detail)

    assert success is True
    assert second.id == first.id
    assert await _order_count(db) == 1  # ikinci cagri yeni siparis acmaz
    await db.refresh(product)
    assert product.stock == 8  # stok ikinci kez dusmedi


async def test_terk_edilmis_taslaklar_temizlenir(db):
    _user, _product, _cart, payment = await _setup(db)
    payment.created_at = datetime.now(timezone.utc) - timedelta(minutes=60)
    await db.commit()

    assert await pc.purge_abandoned_drafts(db) == 1
    assert (await db.execute(select(func.count()).select_from(Payment))).scalar_one() == 0


async def test_odenmis_kayit_temizlenmez(db):
    _user, _product, _cart, payment = await _setup(db)
    await pc.finalize(db, payment, {"paymentStatus": "SUCCESS", "paidPrice": "200.00"})
    payment.created_at = datetime.now(timezone.utc) - timedelta(minutes=60)
    await db.commit()

    assert await pc.purge_abandoned_drafts(db) == 0
    assert (await db.execute(select(func.count()).select_from(Payment))).scalar_one() == 1
