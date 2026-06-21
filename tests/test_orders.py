"""Siparis listeleme/temizleme: odenmemis (pending) siparisler gizlenir ve
terk edilenler purge_stale_pending ile silinir (Bug 2)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.controllers import order_controller as oc
from app.models.order import Order, OrderStatus
from app.models.payment import Payment, PaymentStatus
from app.models.user import User


async def _user(db) -> User:
    u = User(email="buyer@test.com", password_hash="x")
    db.add(u)
    await db.flush()
    return u


def _order(user_id: int, status: OrderStatus, number: str) -> Order:
    return Order(
        user_id=user_id,
        order_number=number,
        status=status,
        subtotal=Decimal("10.00"),
        total=Decimal("10.00"),
        currency="TRY",
    )


@pytest.mark.asyncio
async def test_list_user_orders_hides_pending(db):
    user = await _user(db)
    db.add(_order(user.id, OrderStatus.pending, "ORD-P"))
    db.add(_order(user.id, OrderStatus.paid, "ORD-OK"))
    await db.commit()

    orders = await oc.list_user_orders(db, user.id)
    assert [o.status for o in orders] == [OrderStatus.paid]


@pytest.mark.asyncio
async def test_admin_list_hides_pending_by_default_but_filter_shows(db):
    user = await _user(db)
    db.add(_order(user.id, OrderStatus.pending, "ORD-P"))
    db.add(_order(user.id, OrderStatus.paid, "ORD-OK"))
    await db.commit()

    default = await oc.list_orders(db)
    assert all(o.status != OrderStatus.pending for o in default["items"])

    filtered = await oc.list_orders(db, status_filter=OrderStatus.pending)
    assert [o.status for o in filtered["items"]] == [OrderStatus.pending]


@pytest.mark.asyncio
async def test_purge_removes_only_stale_pending_with_payment(db):
    user = await _user(db)
    old_pending = _order(user.id, OrderStatus.pending, "ORD-OLD")
    fresh_pending = _order(user.id, OrderStatus.pending, "ORD-FRESH")
    paid = _order(user.id, OrderStatus.paid, "ORD-PAID")
    db.add_all([old_pending, fresh_pending, paid])
    await db.flush()

    old_pending.created_at = datetime.now(timezone.utc) - timedelta(minutes=60)
    paid.created_at = datetime.now(timezone.utc) - timedelta(minutes=60)
    db.add(
        Payment(
            order_id=old_pending.id,
            provider="iyzico",
            conversation_id="c1",
            status=PaymentStatus.initialized,
        )
    )
    await db.commit()

    purged = await oc.purge_stale_pending(db, user_id=user.id)
    assert purged == 1

    remaining = {
        o.order_number for o in (await db.execute(select(Order))).scalars().all()
    }
    assert remaining == {"ORD-FRESH", "ORD-PAID"}
    # Iliskili odeme kaydi da silinmeli (orphan birakma).
    assert (await db.execute(select(func.count()).select_from(Payment))).scalar_one() == 0
