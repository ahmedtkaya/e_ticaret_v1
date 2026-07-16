"""Tum modelleri tek noktadan import et.

Alembic autogenerate ve relationship cozumlemesi icin tum model siniflari
Base.metadata'ya kayitli olmalidir. Yeni model ekleyince buraya da ekle.
"""
from app.models.base import Base
from app.models.user import User, UserRole
from app.models.category import Category
from app.models.product import Product
from app.models.product_image import ProductImage
from app.models.badge import Badge, product_badges
from app.models.variant import (
    VariantAttribute,
    VariantAttributeValue,
    ProductVariant,
    product_variant_values,
)
from app.models.cart import Cart, CartItem, CartStatus
from app.models.order import Order, OrderItem, OrderStatus
from app.models.discount import (
    ProductDiscount,
    CartDiscount,
    DiscountType,
    CartDiscountType,
)
from app.models.payment import Payment, PaymentStatus
from app.models.setting import Setting
from app.models.slider import Slider
from app.models.story import Story
from app.models.page import Page
from app.models.menu_item import MenuItem
from app.models.footer_menu_item import FooterMenuItem
from app.models.contact_message import ContactMessage
from app.models.audit_log import AuditLog
from app.models.blog_category import BlogCategory
from app.models.blog_post import BlogPost

__all__ = [
    "Base",
    "User",
    "UserRole",
    "Category",
    "Product",
    "ProductImage",
    "Badge",
    "product_badges",
    "VariantAttribute",
    "VariantAttributeValue",
    "ProductVariant",
    "product_variant_values",
    "Cart",
    "CartItem",
    "CartStatus",
    "Order",
    "OrderItem",
    "OrderStatus",
    "ProductDiscount",
    "CartDiscount",
    "DiscountType",
    "CartDiscountType",
    "Payment",
    "PaymentStatus",
    "Setting",
    "Slider",
    "Story",
    "Page",
    "MenuItem",
    "FooterMenuItem",
    "ContactMessage",
    "AuditLog",
    "BlogCategory",
    "BlogPost",
]
