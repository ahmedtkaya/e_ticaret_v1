"""Siparis is mantigi: odeme oncesi taslak (DB'ye yazilmaz), odeme sonrasi siparis.

Siparis kaydi YALNIZCA iyzico odemeyi onayladiginda olusturulur
(CLAUDE.md Bolum 5.1). Odeme oncesinde siparis icerigi `build_draft` ile JSON
snapshot olarak uretilir ve `payments.draft` icinde tasinir; boylece odenmemis
siparis `orders` tablosuna hic girmez. Stok dusumu, kupon sayaci ve sepetin
converted olmasi da siparis olusurken (yani odeme onayinda) yapilir ve
idempotenttir (ayni token icin ikinci kez siparis olusturulmaz).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.discount_controller import CartCalculation, q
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
    """Eski `pending` siparisleri ve odeme kayitlarini siler (GERIYE DONUK).

    Yeni akista odenmemis siparis hic olusmaz; bu temizlik, taslak akisina
    gecmeden once yazilmis eski pending satirlari icindir.
    user_id verilirse yalnizca o kullanicinin kayitlari temizlenir.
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


def build_draft(
    *,
    user: User,
    calc: CartCalculation,
    billing: dict,
    shipping: dict,
) -> dict:
    """Odeme oncesi siparis taslagi (JSON snapshot) uretir — DB'ye YAZMAZ.

    Kalem `ref` degerleri iyzico basketItem id'si olarak gider; odeme onayinda
    donen `itemTransactions` bu ref'ler uzerinden yeni OrderItem'lara eslenir.
    Para alanlari JSON tasinabilirligi icin string olarak saklanir.
    """
    if not calc.lines:
        raise AppError("Sepetiniz bos.")

    items = []
    for idx, line in enumerate(calc.lines, start=1):
        variant = getattr(line, "variant", None)
        line_discount = (line.original_unit_price - line.unit_price) * line.quantity
        items.append(
            {
                "ref": str(idx),
                "product_id": line.product.id,
                "variant_id": variant.id if variant else None,
                "variant_label": variant.label if variant else None,  # snapshot
                "product_name": line.product.name,  # snapshot
                "unit_price": str(q(line.unit_price)),
                "quantity": line.quantity,
                "line_discount": str(q(Decimal(line_discount))),
                "line_total": str(q(line.line_total)),
            }
        )

    return {
        "order_number": generate_order_number(),
        "user_id": user.id,
        "currency": "TRY",
        "subtotal": str(q(calc.subtotal)),
        "discount_total": str(q(calc.coupon_discount)),
        "total": str(q(calc.total)),
        "applied_coupon_id": calc.coupon.id if calc.coupon else None,
        "billing_address": billing,
        "shipping_address": shipping,
        "items": items,
    }


async def create_paid_order(
    db: AsyncSession,
    draft: dict,
    *,
    transaction_map: dict[str, str] | None = None,
) -> Order:
    """Odeme onaylandiktan SONRA siparisi olusturur (status=paid).

    Stok duser, kupon sayacini artirir, kullanicinin aktif sepetlerini
    converted yapar. Commit etmez — cagiran (payment_controller.finalize)
    odeme kaydiyla birlikte tek transaction'da commit eder.
    transaction_map: {draft item ref: iyzico paymentTransactionId}
    """
    if not draft or not draft.get("items"):
        raise AppError("Odeme taslagi bulunamadi.")

    user_id = draft.get("user_id")
    order = Order(
        user_id=user_id,
        order_number=draft["order_number"],
        status=OrderStatus.paid,
        subtotal=Decimal(draft["subtotal"]),
        discount_total=Decimal(draft["discount_total"]),
        total=Decimal(draft["total"]),
        currency=draft.get("currency", "TRY"),
        billing_address=draft.get("billing_address"),
        shipping_address=draft.get("shipping_address"),
        applied_coupon_id=draft.get("applied_coupon_id"),
    )
    db.add(order)
    await db.flush()

    tx_map = transaction_map or {}
    for line in draft["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=line.get("product_id"),
                variant_id=line.get("variant_id"),
                variant_label=line.get("variant_label"),
                product_name=line["product_name"],
                unit_price=Decimal(line["unit_price"]),
                quantity=line["quantity"],
                line_discount=Decimal(line.get("line_discount", "0")),
                line_total=Decimal(line["line_total"]),
                # iyzico kirilim ID -> iade icin zorunlu (CLAUDE.md Bolum 5.6)
                iyzico_payment_transaction_id=tx_map.get(str(line.get("ref"))),
            )
        )

        # Stok dus (varyantli kalemde varyant stogu, degilse urun stogu).
        if line.get("variant_id"):
            variant = await db.get(ProductVariant, line["variant_id"])
            if variant:
                variant.stock = max(0, variant.stock - line["quantity"])
        elif line.get("product_id"):
            product = await db.get(Product, line["product_id"])
            if product:
                product.stock = max(0, product.stock - line["quantity"])

    # Kupon kullanim sayacini artir
    if order.applied_coupon_id:
        coupon = await db.get(CartDiscount, order.applied_coupon_id)
        if coupon:
            coupon.used_count += 1

    # Kullaniciya ait aktif sepetleri converted yap
    if user_id:
        carts = (
            await db.execute(
                select(Cart).where(Cart.user_id == user_id, Cart.status == CartStatus.active)
            )
        ).scalars().all()
        for c in carts:
            c.status = CartStatus.converted

    await db.flush()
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
