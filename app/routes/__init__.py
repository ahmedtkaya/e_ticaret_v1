"""Tum router'lari FastAPI app'e baglar.

Storefront router'lari kok altinda; admin router'lari /admin prefix'i altinda
ve require_admin ile korunur (router seviyesinde dependency).
"""
from __future__ import annotations

from fastapi import Depends, FastAPI

from app.core.deps import require_admin


def register_routes(app: FastAPI) -> None:
    # --- Storefront ---
    from app.routes.shop import auth, blog, cart, checkout, contact, home, pages, product

    app.include_router(home.router, tags=["shop"])
    app.include_router(auth.router, tags=["auth"])
    app.include_router(product.router, tags=["product"])
    app.include_router(pages.router, tags=["shop"])
    app.include_router(blog.router, tags=["shop"])
    app.include_router(contact.router, tags=["shop"])
    app.include_router(cart.router, prefix="/sepet", tags=["cart"])
    app.include_router(checkout.router, tags=["checkout"])

    # --- Admin (tamami require_admin ile korunur) ---
    from app.routes.admin import (
        audit_logs,
        badges,
        blog,
        blog_categories,
        categories,
        contact,
        content,
        dashboard,
        discounts,
        footer,
        header,
        orders,
        products,
        settings,
        site_management,
        users,
        variants,
    )

    admin_guard = [Depends(require_admin)]
    app.include_router(
        dashboard.router, prefix="/admin", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        products.router, prefix="/admin/urunler", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        categories.router,
        prefix="/admin/kategoriler",
        tags=["admin"],
        dependencies=admin_guard,
    )
    app.include_router(
        variants.router,
        prefix="/admin/varyantlar",
        tags=["admin"],
        dependencies=admin_guard,
    )
    app.include_router(
        badges.router, prefix="/admin/rozetler", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        discounts.router,
        prefix="/admin/indirimler",
        tags=["admin"],
        dependencies=admin_guard,
    )
    app.include_router(
        orders.router, prefix="/admin/siparisler", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        users.router, prefix="/admin/kullanicilar", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        content.router, prefix="/admin/icerik", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        site_management.router,
        prefix="/admin/site-yonetimi",
        tags=["admin"],
        dependencies=admin_guard,
    )
    app.include_router(
        blog_categories.router,
        prefix="/admin/blog-kategorileri",
        tags=["admin"],
        dependencies=admin_guard,
    )
    app.include_router(
        blog.router, prefix="/admin/blog", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        header.router, prefix="/admin/header", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        footer.router, prefix="/admin/footer", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        contact.router, prefix="/admin/iletisim", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        settings.router, prefix="/admin/ayarlar", tags=["admin"], dependencies=admin_guard
    )
    app.include_router(
        audit_logs.router,
        prefix="/admin/denetim-kayitlari",
        tags=["admin"],
        dependencies=admin_guard,
    )
