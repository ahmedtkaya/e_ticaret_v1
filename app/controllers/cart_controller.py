"""Sepet is mantigi: misafir (session_id) + uye (user_id).

cart_items.unit_price eklendigi andaki baz fiyat snapshot'idir. Sepet tutarlari
ise discount_controller.calculate ile CANLI hesaplanir (tek dogruluk kaynagi).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError, NotFoundError
from app.models.cart import Cart, CartItem, CartStatus
from app.models.product import Product
from app.models.product_image import ProductImage  # noqa: F401  (selectinload icin)
from app.models.user import User
from app.models.variant import ProductVariant


async def _load_active_cart(
    db: AsyncSession, *, user_id: int | None, session_id: str | None
) -> Cart | None:
    stmt = select(Cart).where(Cart.status == CartStatus.active)
    if user_id is not None:
        stmt = stmt.where(Cart.user_id == user_id)
    elif session_id is not None:
        stmt = stmt.where(Cart.session_id == session_id, Cart.user_id.is_(None))
    else:
        return None
    stmt = (
        stmt.options(
            selectinload(Cart.items)
            .selectinload(CartItem.product)
            .selectinload(Product.images),
            # Secilen varyant + degerleri (etiket/fiyat farki icin).
            selectinload(Cart.items).selectinload(CartItem.variant),
        )
        .order_by(Cart.created_at.desc())
        # identity-map'te zaten yuklu cart/items'i tazele (stale koleksiyon onler).
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalars().first()


async def get_or_create_cart(
    db: AsyncSession, *, user: User | None, session_id: str | None
) -> Cart:
    cart = await _load_active_cart(
        db, user_id=user.id if user else None, session_id=session_id
    )
    if cart:
        return cart
    cart = Cart(
        user_id=user.id if user else None,
        session_id=None if user else session_id,
        status=CartStatus.active,
    )
    db.add(cart)
    await db.commit()
    # items'i selectinload ile birlikte yeniden yukle (lazy erisim hatasini onler).
    return await _load_active_cart(
        db, user_id=user.id if user else None, session_id=session_id
    )


async def get_cart(db: AsyncSession, *, user: User | None, session_id: str | None) -> Cart | None:
    return await _load_active_cart(
        db, user_id=user.id if user else None, session_id=session_id
    )


async def add_item(
    db: AsyncSession,
    cart: Cart,
    product_id: int,
    quantity: int,
    variant_id: int | None = None,
) -> Cart:
    # Varyantlari da yukle. db.get identity-map'teki ornegi options'siz dondurebilecegi
    # icin select + populate_existing ile zorla (lazy-load/MissingGreenlet onler).
    product = (
        await db.execute(
            select(Product)
            .where(Product.id == product_id)
            .options(selectinload(Product.variants))
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if not product or not product.is_active:
        raise NotFoundError("Urun bulunamadi.")

    variant: ProductVariant | None = None
    if product.has_variants:
        if not variant_id:
            raise AppError("Lutfen bir varyant secin.")
        variant = await db.get(ProductVariant, variant_id)
        if not variant or variant.product_id != product_id or not variant.is_active:
            raise NotFoundError("Secilen varyant bulunamadi.")
    elif variant_id:
        # Varyantsiz urun icin gonderilen varyant goz ardi edilir.
        variant_id = None

    available = variant.stock if variant else product.stock
    unit_price = (product.price + variant.price_diff) if variant else product.price

    existing = next(
        (i for i in cart.items if i.product_id == product_id and i.variant_id == variant_id),
        None,
    )
    desired = (existing.quantity if existing else 0) + quantity
    if desired > available:
        raise AppError(f"Yetersiz stok. En fazla {available} adet eklenebilir.")

    if existing:
        existing.quantity = desired
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                variant_id=variant_id,
                quantity=quantity,
                unit_price=unit_price,  # baz fiyat snapshot (varyant farki dahil)
            )
        )
    await db.commit()
    return await _reload(db, cart)


async def update_quantity(db: AsyncSession, cart: Cart, item_id: int, quantity: int) -> Cart:
    item = next((i for i in cart.items if i.id == item_id), None)
    if not item:
        raise NotFoundError("Sepet kalemi bulunamadi.")
    if quantity <= 0:
        await db.delete(item)
    else:
        # Varyantli kalemde stok varyanttan, degilse urunden kontrol edilir.
        available = item.variant.stock if item.variant else (item.product.stock if item.product else 0)
        if quantity > available:
            raise AppError(f"Yetersiz stok. En fazla {available} adet.")
        item.quantity = quantity
    await db.commit()
    return await _reload(db, cart)


async def remove_item(db: AsyncSession, cart: Cart, item_id: int) -> Cart:
    item = next((i for i in cart.items if i.id == item_id), None)
    if item:
        await db.delete(item)
        await db.commit()
    return await _reload(db, cart)


async def item_count(cart: Cart | None) -> int:
    if not cart:
        return 0
    return sum(i.quantity for i in cart.items)


async def merge_guest_into_user(db: AsyncSession, *, session_id: str, user: User) -> None:
    """Giris yapinca misafir sepetini uye sepetine tasir."""
    if not session_id:
        return
    guest = await _load_active_cart(db, user_id=None, session_id=session_id)
    if not guest or not guest.items:
        return
    user_cart = await get_or_create_cart(db, user=user, session_id=None)
    for gi in list(guest.items):
        existing = next(
            (
                i
                for i in user_cart.items
                if i.product_id == gi.product_id and i.variant_id == gi.variant_id
            ),
            None,
        )
        if existing:
            existing.quantity += gi.quantity
        else:
            db.add(
                CartItem(
                    cart_id=user_cart.id,
                    product_id=gi.product_id,
                    variant_id=gi.variant_id,
                    quantity=gi.quantity,
                    unit_price=gi.unit_price,
                )
            )
    guest.status = CartStatus.abandoned
    await db.commit()


async def _reload(db: AsyncSession, cart: Cart) -> Cart:
    return await _load_active_cart(
        db, user_id=cart.user_id, session_id=cart.session_id
    )
