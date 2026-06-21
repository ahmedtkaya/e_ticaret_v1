"""Indirim hesaplama motoru -- TEK kaynak dogruluk (CLAUDE.md Bolum 6.5 + 13).

Sira:
  1. Her kalem icin urun/kategori bazli indirim -> kalem net fiyati.
  2. Ara toplam = Σ kalem net fiyati.
  3. Sepet bazli indirim/kupon (esik, tavan, kullanim limiti) uygula.
  4. iyzico'ya gonderilirken kalem fiyatlarina yansitilir (payment_controller).

Para her yerde Decimal; sonuclar 0.01'e quantize edilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.cart import Cart
from app.models.discount import (
    CartDiscount,
    CartDiscountType,
    DiscountType,
    ProductDiscount,
)
from app.models.order import Order

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def q(amount: Decimal) -> Decimal:
    return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


# --- Urun bazli indirim --------------------------------------------------
@dataclass
class DiscountInfo:
    has_discount: bool = False
    final_price: Decimal = ZERO
    percent_off: int = 0
    discount_amount: Decimal = ZERO


def _apply_product_discount(price: Decimal, discount: ProductDiscount) -> Decimal:
    if discount.discount_type == DiscountType.percent:
        net = price * (Decimal("100") - Decimal(discount.value)) / Decimal("100")
    else:  # fixed
        net = price - Decimal(discount.value)
    return q(max(net, ZERO))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _date_ok(d) -> bool:
    now = _now()
    if d.starts_at and d.starts_at > now:
        return False
    if d.ends_at and d.ends_at < now:
        return False
    return True


async def _load_product_discounts(db: AsyncSession, product_ids, category_ids):
    stmt = select(ProductDiscount).where(
        ProductDiscount.is_active.is_(True),
        or_(
            ProductDiscount.product_id.in_(product_ids or [-1]),
            ProductDiscount.category_id.in_(category_ids or [-1]),
        ),
    )
    return list((await db.execute(stmt)).scalars().all())


async def attach_discount_info(db: AsyncSession, products: list) -> None:
    """Her urune .discount_info ekler (template product_card kullanir)."""
    if not products:
        return
    product_ids = [p.id for p in products]
    category_ids = [p.category_id for p in products if p.category_id]
    discounts = [d for d in await _load_product_discounts(db, product_ids, category_ids) if _date_ok(d)]

    by_product: dict[int, list] = {}
    by_category: dict[int, list] = {}
    for d in discounts:
        if d.product_id:
            by_product.setdefault(d.product_id, []).append(d)
        elif d.category_id:
            by_category.setdefault(d.category_id, []).append(d)

    for p in products:
        candidates = list(by_product.get(p.id, []))
        if p.category_id:
            candidates += by_category.get(p.category_id, [])
        info = DiscountInfo(final_price=q(p.price))
        best_price = q(p.price)
        for d in candidates:
            net = _apply_product_discount(p.price, d)
            if net < best_price:
                best_price = net
        if best_price < q(p.price):
            amount = q(p.price) - best_price
            info = DiscountInfo(
                has_discount=True,
                final_price=best_price,
                discount_amount=amount,
                percent_off=int((amount / p.price * 100).to_integral_value(ROUND_HALF_UP)),
            )
        p.discount_info = info  # type: ignore[attr-defined]


async def net_unit_price(db: AsyncSession, product) -> Decimal:
    """Tek bir urunun indirimli birim fiyati (sepete eklerken snapshot icin)."""
    await attach_discount_info(db, [product])
    return product.discount_info.final_price  # type: ignore[attr-defined]


# --- Sepet hesabi --------------------------------------------------------
@dataclass
class CartLine:
    item: object
    product: object
    quantity: int
    unit_price: Decimal          # indirimli birim fiyat (varyant farki dahil)
    line_total: Decimal          # unit_price * quantity
    original_unit_price: Decimal
    variant: object | None = None  # secilen ProductVariant (varsa)


@dataclass
class CartCalculation:
    lines: list[CartLine] = field(default_factory=list)
    subtotal: Decimal = ZERO            # kalem indirimleri sonrasi ara toplam
    coupon: CartDiscount | None = None
    coupon_discount: Decimal = ZERO     # sepet bazli indirim tutari
    free_shipping: bool = False
    total: Decimal = ZERO               # odenecek tutar
    item_count: int = 0


async def _validate_coupon(
    db: AsyncSession, code: str, subtotal: Decimal, user_id: int | None
) -> CartDiscount:
    result = await db.execute(select(CartDiscount).where(CartDiscount.code == code.strip()))
    coupon = result.scalar_one_or_none()
    if not coupon or not coupon.is_active:
        raise AppError("Kupon kodu gecersiz.")
    if not _date_ok(coupon):
        raise AppError("Kuponun suresi gecmis veya henuz baslamamis.")
    if coupon.min_cart_total and subtotal < Decimal(coupon.min_cart_total):
        raise AppError(f"Bu kupon icin minimum sepet tutari {q(coupon.min_cart_total)} TL.")
    if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
        raise AppError("Kupon kullanim limiti dolmus.")
    if coupon.per_user_limit is not None and user_id is not None:
        used = (
            await db.execute(
                select(Order.id).where(
                    Order.user_id == user_id, Order.applied_coupon_id == coupon.id
                )
            )
        ).all()
        if len(used) >= coupon.per_user_limit:
            raise AppError("Bu kuponu kullanim limitinize ulastiniz.")
    return coupon


def _coupon_discount_amount(coupon: CartDiscount, subtotal: Decimal) -> Decimal:
    if coupon.discount_type == CartDiscountType.free_shipping:
        return ZERO
    if coupon.discount_type == CartDiscountType.percent:
        amount = subtotal * Decimal(coupon.value) / Decimal("100")
    else:  # fixed
        amount = Decimal(coupon.value)
    if coupon.max_discount is not None:
        amount = min(amount, Decimal(coupon.max_discount))
    return q(min(amount, subtotal))


async def calculate(
    db: AsyncSession,
    cart: Cart,
    *,
    coupon_code: str | None = None,
    user_id: int | None = None,
) -> CartCalculation:
    """Sepet icin tum tutarlari hesaplar (tek dogruluk kaynagi)."""
    calc = CartCalculation()

    products = [item.product for item in cart.items if item.product]
    await attach_discount_info(db, products)

    for item in cart.items:
        product = item.product
        if not product:
            continue
        # Varyant fiyat farki indirimden SONRA eklenir (indirim temel fiyata uygulanir).
        variant = getattr(item, "variant", None)
        diff = Decimal(variant.price_diff) if variant else ZERO
        unit = q(max(product.discount_info.final_price + diff, ZERO))  # type: ignore[attr-defined]
        line_total = q(unit * item.quantity)
        calc.lines.append(
            CartLine(
                item=item,
                product=product,
                quantity=item.quantity,
                unit_price=unit,
                line_total=line_total,
                original_unit_price=q(max(product.price + diff, ZERO)),
                variant=variant,
            )
        )
        calc.subtotal += line_total
        calc.item_count += item.quantity

    calc.subtotal = q(calc.subtotal)

    if coupon_code:
        coupon = await _validate_coupon(db, coupon_code, calc.subtotal, user_id)
        calc.coupon = coupon
        calc.free_shipping = coupon.discount_type == CartDiscountType.free_shipping
        calc.coupon_discount = _coupon_discount_amount(coupon, calc.subtotal)

    calc.total = q(calc.subtotal - calc.coupon_discount)
    return calc


# --- Admin CRUD ----------------------------------------------------------
async def list_product_discounts(db: AsyncSession) -> list[ProductDiscount]:
    stmt = select(ProductDiscount).order_by(ProductDiscount.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def list_coupons(db: AsyncSession) -> list[CartDiscount]:
    stmt = select(CartDiscount).order_by(CartDiscount.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def create_product_discount(db: AsyncSession, data) -> ProductDiscount:
    if not data.product_id and not data.category_id:
        raise AppError("Urun veya kategori secmelisiniz.")
    discount = ProductDiscount(
        product_id=data.product_id or None,
        category_id=data.category_id or None,
        discount_type=data.discount_type,
        value=data.value,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        is_active=data.is_active,
    )
    db.add(discount)
    await db.commit()
    await db.refresh(discount)
    return discount


async def create_coupon(db: AsyncSession, data) -> CartDiscount:
    if data.code:
        exists = (
            await db.execute(select(CartDiscount.id).where(CartDiscount.code == data.code.strip()))
        ).first()
        if exists:
            raise AppError("Bu kupon kodu zaten kullaniliyor.")
    coupon = CartDiscount(
        code=data.code.strip() if data.code else None,
        discount_type=data.discount_type,
        value=data.value,
        min_cart_total=data.min_cart_total,
        max_discount=data.max_discount,
        usage_limit=data.usage_limit,
        per_user_limit=data.per_user_limit,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        is_active=data.is_active,
    )
    db.add(coupon)
    await db.commit()
    await db.refresh(coupon)
    return coupon


async def toggle_product_discount(db: AsyncSession, discount_id: int) -> None:
    d = await db.get(ProductDiscount, discount_id)
    if not d:
        raise AppError("Indirim bulunamadi.", 404)
    d.is_active = not d.is_active
    await db.commit()


async def toggle_coupon(db: AsyncSession, coupon_id: int) -> None:
    c = await db.get(CartDiscount, coupon_id)
    if not c:
        raise AppError("Kupon bulunamadi.", 404)
    c.is_active = not c.is_active
    await db.commit()


async def delete_product_discount(db: AsyncSession, discount_id: int) -> None:
    d = await db.get(ProductDiscount, discount_id)
    if d:
        await db.delete(d)
        await db.commit()


async def delete_coupon(db: AsyncSession, coupon_id: int) -> None:
    c = await db.get(CartDiscount, coupon_id)
    if c:
        await db.delete(c)
        await db.commit()
