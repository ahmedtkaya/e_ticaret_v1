"""Admin dashboard istatistikleri + kullanici yonetimi."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers import setting_controller
from app.core import geo
from app.core.exceptions import AppError, NotFoundError
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.user import User, UserRole

REVENUE_STATUSES = [
    OrderStatus.paid,
    OrderStatus.preparing,
    OrderStatus.shipped,
    OrderStatus.delivered,
]
LOW_STOCK_THRESHOLD = 5
# Haritada gosterilecek siparisler: odemesi hic tamamlanmamis (pending) olanlar
# terk edilmis checkout denemesidir, konum dagilimini bozar.
MAP_EXCLUDED_STATUSES = [OrderStatus.pending]


async def order_map_points(db: AsyncSession) -> dict:
    """Siparisleri teslimat ilinde grupla -> harita noktalari.

    `shipping_address` JSON kolonu; JSONB/JSON operatorleri backend'e gore
    degistigi icin (CLAUDE.md Bolum 4: modeller tasinabilir tiplerle yazilir)
    gruplama SQL'de degil Python'da yapilir. Sorgu yalnizca iki kolon ceker.
    """
    rows = (
        await db.execute(
            select(Order.shipping_address, Order.total).where(
                Order.status.notin_(MAP_EXCLUDED_STATUSES)
            )
        )
    ).all()

    buckets: dict[str, dict] = {}
    unresolved = 0
    for address, total in rows:
        address = address if isinstance(address, dict) else {}
        city, lat, lng = address.get("city"), address.get("latitude"), address.get("longitude")

        if city and lat is not None and lng is not None:
            # Checkout'ta dropdown'dan secilmis: koordinat siparisle saklandi.
            name, lat, lng = city, float(lat), float(lng)
        else:
            # Dropdown oncesi eski siparisler: serbest metin il adindan coz.
            hit = geo.resolve_city(city)
            if hit is None:
                unresolved += 1
                continue
            name, lat, lng = hit

        bucket = buckets.setdefault(
            name, {"city": name, "lat": lat, "lng": lng, "count": 0, "total": Decimal(0)}
        )
        bucket["count"] += 1
        bucket["total"] += Decimal(total or 0)

    points = sorted(buckets.values(), key=lambda b: (-b["count"], b["city"]))
    return {
        "points": points,
        "unresolved": unresolved,
        "total_mapped": sum(p["count"] for p in points),
    }


async def dashboard_stats(db: AsyncSession) -> dict:
    total_orders = (await db.execute(select(func.count()).select_from(Order))).scalar_one()
    pending_orders = (
        await db.execute(
            select(func.count()).select_from(Order).where(Order.status == OrderStatus.pending)
        )
    ).scalar_one()
    revenue = (
        await db.execute(
            select(func.coalesce(func.sum(Order.total), 0)).where(Order.status.in_(REVENUE_STATUSES))
        )
    ).scalar_one()
    total_products = (
        await db.execute(
            select(func.count()).select_from(Product).where(Product.is_active.is_(True))
        )
    ).scalar_one()
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()

    low_stock = list(
        (
            await db.execute(
                select(Product)
                .where(Product.is_active.is_(True), Product.stock <= LOW_STOCK_THRESHOLD)
                .order_by(Product.stock.asc())
                .limit(10)
            )
        ).scalars().all()
    )
    # low_stock listesi 10 ile sinirli; ozet kartindaki sayi gercek toplami gostersin
    low_stock_count = (
        await db.execute(
            select(func.count())
            .select_from(Product)
            .where(Product.is_active.is_(True), Product.stock <= LOW_STOCK_THRESHOLD)
        )
    ).scalar_one()

    recent_orders = list(
        (
            await db.execute(
                select(Order)
                .options(selectinload(Order.user))
                .order_by(Order.created_at.desc())
                .limit(8)
            )
        ).scalars().all()
    )

    revenue_dec = Decimal(revenue or 0)
    # Ciro hedefi ilerlemesi: kalan tutar + yuzde (en fazla %100). Hedef admin
    # ayarlarindan gelir (yoksa varsayilan).
    revenue_goal = await setting_controller.get_revenue_goal(db)
    revenue_remaining = max(Decimal(0), revenue_goal - revenue_dec)
    revenue_progress = (
        round(min(Decimal(100), revenue_dec / revenue_goal * 100), 1)
        if revenue_goal > 0
        else Decimal(0)
    )

    return {
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "revenue": revenue_dec,
        "revenue_goal": revenue_goal,
        "revenue_remaining": revenue_remaining,
        "revenue_progress": float(revenue_progress),
        "total_products": total_products,
        "total_users": total_users,
        "low_stock": low_stock,
        "low_stock_count": low_stock_count,
        "recent_orders": recent_orders,
        "order_map": await order_map_points(db),
    }


# --- Kullanici yonetimi --------------------------------------------------
async def list_users(db: AsyncSession) -> list[User]:
    return list(
        (await db.execute(select(User).order_by(User.created_at.desc()))).scalars().all()
    )


async def set_role(db: AsyncSession, user_id: int, role: UserRole) -> None:
    user = await db.get(User, user_id)
    if not user:
        raise NotFoundError("Kullanici bulunamadi.")
    user.role = role
    await db.commit()


async def toggle_active(db: AsyncSession, user_id: int, *, current_admin_id: int) -> None:
    user = await db.get(User, user_id)
    if not user:
        raise NotFoundError("Kullanici bulunamadi.")
    if user.id == current_admin_id:
        raise AppError("Kendi hesabinizi pasiflestiremezsiniz.")
    user.is_active = not user.is_active
    await db.commit()
