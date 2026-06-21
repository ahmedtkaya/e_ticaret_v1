from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock: int = Field(ge=0, default=0)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    is_featured: bool = False


class ProductUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock: int = Field(ge=0)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    is_featured: bool = False
    is_active: bool = True


class ProductRead(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    price: Decimal
    stock: int
    category_id: int | None = None
    sku: str | None = None
    is_featured: bool
    is_active: bool

    model_config = {"from_attributes": True}
