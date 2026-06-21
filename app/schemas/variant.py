"""Varyant giris/cikis dogrulama semalari (Pydantic v2).

- VariantAttribute*: merkezi katalog tipi (Renk, Olcu).
- VariantValue*    : tipin degeri (Kirmizi, M).
- ProductVariant*  : urunun kombinasyonu (value_ids + stok + fiyat farki).
"""
from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


# --- Varyant tipi (attribute) --------------------------------------------
class VariantAttributeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    sort_order: int = 0


class VariantAttributeUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    sort_order: int = 0
    is_active: bool = True


# --- Varyant degeri (value) ----------------------------------------------
class VariantValueCreate(BaseModel):
    attribute_id: int
    value: str = Field(min_length=1, max_length=80)
    sort_order: int = 0


class VariantValueUpdate(BaseModel):
    value: str = Field(min_length=1, max_length=80)
    sort_order: int = 0
    is_active: bool = True


# --- Urun varyanti (kombinasyon) -----------------------------------------
class ProductVariantCreate(BaseModel):
    value_ids: list[int] = Field(min_length=1)
    stock: int = Field(ge=0, default=0)
    price_diff: Decimal = Field(default=Decimal("0"), max_digits=12, decimal_places=2)
    sku: str | None = Field(default=None, max_length=64)


class ProductVariantUpdate(BaseModel):
    stock: int = Field(ge=0, default=0)
    price_diff: Decimal = Field(default=Decimal("0"), max_digits=12, decimal_places=2)
    sku: str | None = Field(default=None, max_length=64)
    is_active: bool = True
