from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class DiscountType(str, enum.Enum):
    percent = "percent"
    fixed = "fixed"


class CartDiscountType(str, enum.Enum):
    percent = "percent"
    fixed = "fixed"
    free_shipping = "free_shipping"


class ProductDiscount(Base, TimestampMixin):
    """Urun veya kategori bazli indirim (CLAUDE.md Bolum 4)."""

    __tablename__ = "product_discounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), index=True
    )
    discount_type: Mapped[DiscountType] = mapped_column(
        Enum(DiscountType, name="product_discount_type"), nullable=False
    )
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CartDiscount(Base, TimestampMixin):
    """Sepet bazli indirim / kupon (CLAUDE.md Bolum 4)."""

    __tablename__ = "cart_discounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    discount_type: Mapped[CartDiscountType] = mapped_column(
        Enum(CartDiscountType, name="cart_discount_type"), nullable=False
    )
    value: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), nullable=False
    )
    min_cart_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    max_discount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    per_user_limit: Mapped[int | None] = mapped_column(Integer)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
