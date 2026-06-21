"""Siparis is mantigi: pending order olustur, odeme sonrasi paid'e cek (idempotent).

Stok yalnizca odeme basariyla onaylandiginda dusulur ve idempotenttir
(CLAUDE.md Bolum 5.4: zaten paid ise tekrar stok dusme).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.discount_controller import CartCalculation
from app.core.exceptions import AppError, NotFoundError
from app.core.utils import generate_order_number
from app.models.cart import Cart, CartStatus
from app.models.discount import CartDiscount
from app.models.order import Order, OrderItem, OrderStatus
from app.models.payment import Payment
from app.models.product import Product
from app.models.user import User
from app.models.variant import ProductVariant

# Terk edilmis (odenmemis) pending siparisler bu sure sonunda temizlenir.
# Esik, in-flight bir odemeyi (iyzico sayfasinda bekleyen kullanici) silmeyecek
# kadar uzun tutulur.
PENDING_TTL_MINUTES = 30


async def purge_stale_pending(
    db: AsyncSession, *, user_id: int | None = None, older_than_minutes: int = PENDING_TTL_MINUTES
) -> int:
    """Odemesi tamamlanmamis (pending) eski siparisleri ve odeme kayitlarini siler.

    Pending siparis yalnizca iyzico'ya baglanmak icin gecici olarak yazilir;
    odeme basariyla bitmezse kullaniciya/admin'e gosterilmez ve burada temizlenir.
    user_id verilirse yalnizca o kullanicinin terk edilmis denemeleri temizlenir.
    Donen: silinen siparis sayisi.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=older_than_minutes)
    conditions = [Order.status == OrderStatus.pending, Order.created_at < cutoff]
    if user_id is not None:
        conditions.append(Order.user_id == user_id)

    stale_ids = list(
        (await db.execute(select(Order.id).where(*conditions))).scalars().all()
    )
    if not stale_ids:
        return 0

    # FK cascade'e guvenmeden (SQLite/Postgres farki) iliskili satirlari elle sil.
    await db.execute(delete(Payment).where(Payment.order_id.in_(stale_ids)))
    await db.execute(delete(OrderItem).where(OrderItem.order_id.in_(stale_ids)))
    await db.execute(delete(Order).where(Order.id.in_(stale_ids)))
    await db.commit()
    return len(stale_ids)


async def create_pending_order(
    db: AsyncSession,
    *,
    user: User,
    cart: Cart,
    calc: CartCalculation,
    billing: dict,
    shipping: dict,
) -> Order:
    if not calc.lines:
        raise AppError("Sepetiniz bos.")

    # Bu kullanicinin onceki terk edilmis odeme denemelerini temizle.
    await purge_stale_pending(db, user_id=user.id)

    order = Order(
        user_id=user.id,
        order_number=generate_order_number(),
        status=OrderStatus.pending,
        subtotal=calc.subtotal,
        discount_total=calc.coupon_discount,
        total=calc.total,
        currency="TRY",
        billing_address=billing,
        shipping_address=shipping,
        applied_coupon_id=calc.coupon.id if calc.coupon else None,
    )
    db.add(order)
    await db.flush()

    for line in calc.lines:
        line_discount = (line.original_unit_price - line.unit_price) * line.quantity
        variant = getattr(line, "variant", None)
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=line.product.id,
                variant_id=variant.id if variant else None,
                variant_label=variant.label if variant else None,  # snapshot
                product_name=line.product.name,  # snapshot
                unit_price=line.unit_price,
                quantity=line.quantity,
                line_discount=Decimal(line_discount),
                line_total=line.line_total,
            )
        )
    await db.commit()
    return await get_with_items(db, order.id)


async def get_with_items(db: AsyncSession, order_id: int) -> Order:
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.items), selectinload(Order.user))
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if not order:
        raise NotFoundError("Siparis bulunamadi.")
    return order


async def get_by_number(db: AsyncSession, order_number: str) -> Order | None:
    stmt = (
        select(Order)
        .where(Order.order_number == order_number)
        .options(selectinload(Order.items))
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def mark_paid(
    db: AsyncSession,
    order: Order,
    *,
    transaction_map: dict[int, str] | None = None,
) -> bool:
    """Siparisi paid yapar, stok duser, sepeti converted yapar. IDEMPOTENT.

    Donen: True -> ilk kez paid yapildi; False -> zaten odenmisti (no-op).
    transaction_map: {order_item_id: iyzico_paymentTransactionId}
    """
    if order.status != OrderStatus.pending:
        return False  # zaten paid/cancelled/refunded -> tekrar islem yok

    order.status = OrderStatus.paid

    # iyzico kirilim ID'lerini sakla (iade icin zorunlu)
    if transaction_map:
        for item in order.items:
            tx = transaction_map.get(item.id)
            if tx:
                item.iyzico_payment_transaction_id = tx

    # Stok dus (idempotency korumasi: yalnizca pending->paid gecisinde calisir).
    # Varyantli kalemde varyant stogu, degilse urun stogu dusulur.
    for item in order.items:
        if item.variant_id:
            variant = await db.get(ProductVariant, item.variant_id)
            if variant:
                variant.stock = max(0, variant.stock - item.quantity)
        elif item.product_id:
            product = await db.get(Product, item.product_id)
            if product:
                product.stock = max(0, product.stock - item.quantity)

    # Kupon kullanim sayacini artir
    if order.applied_coupon_id:
        coupon = await db.get(CartDiscount, order.applied_coupon_id)
        if coupon:
            coupon.used_count += 1

    # Kullaniciya ait aktif sepetleri converted yap
    carts = (
        await db.execute(
            select(Cart).where(Cart.user_id == order.user_id, Cart.status == CartStatus.active)
        )
    ).scalars().all()
    for c in carts:
        c.status = CartStatus.converted

    await db.commit()
    return True


# --- Admin ---------------------------------------------------------------
ALLOWED_TRANSITIONS = {
    OrderStatus.paid: {OrderStatus.preparing, OrderStatus.cancelled},
    OrderStatus.preparing: {OrderStatus.shipped, OrderStatus.cancelled},
    OrderStatus.shipped: {OrderStatus.delivered},
    OrderStatus.pending: {OrderStatus.cancelled},
}


async def change_status(db: AsyncSession, order_id: int, new_status: OrderStatus) -> Order:
    order = await get_with_items(db, order_id)
    allowed = ALLOWED_TRANSITIONS.get(order.status, set())
    if new_status not in allowed:
        raise AppError(
            f"'{order.status.value}' durumundan '{new_status.value}' durumuna gecilemez."
        )
    order.status = new_status
    await db.commit()
    return order


async def list_orders(
    db: AsyncSession, *, status_filter: OrderStatus | None = None, page: int = 1, per_page: int = 20
) -> dict:
    conditions = []
    if status_filter:
        conditions.append(Order.status == status_filter)
    else:
        # Varsayilan listede odemesi tamamlanmamis pending siparisler gizlenir;
        # gerekirse admin durum filtresiyle (?status=pending) yine gorebilir.
        conditions.append(Order.status != OrderStatus.pending)
    total = (
        await db.execute(select(func.count()).select_from(Order).where(*conditions))
    ).scalar_one()
    stmt = (
        select(Order)
        .where(*conditions)
        .options(selectinload(Order.items), selectinload(Order.user))
        .order_by(Order.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = list((await db.execute(stmt)).scalars().all())
    pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "total": total, "page": page, "pages": pages}


async def list_user_orders(db: AsyncSession, user_id: int) -> list[Order]:
    # Odemesi tamamlanmamis (pending) siparisler musteriye gosterilmez.
    stmt = (
        select(Order)
        .where(Order.user_id == user_id, Order.status != OrderStatus.pending)
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())
