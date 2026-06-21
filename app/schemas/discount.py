from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.discount import CartDiscountType, DiscountType


class ProductDiscountCreate(BaseModel):
    product_id: int | None = None
    category_id: int | None = None
    discount_type: DiscountType
    value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True


class CartDiscountCreate(BaseModel):
    code: str | None = Field(default=None, max_length=64)
    discount_type: CartDiscountType
    value: Decimal = Field(ge=0, max_digits=12, decimal_places=2, default=Decimal("0"))
    min_cart_total: Decimal | None = None
    max_discount: Decimal | None = None
    usage_limit: int | None = None
    per_user_limit: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True
