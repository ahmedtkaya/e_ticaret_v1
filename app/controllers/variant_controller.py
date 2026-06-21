"""Varyant is mantigi: merkezi katalog (tip + deger) ve urun-varyant kombinasyonlari.

Tum tutar mantigi Decimal. Soft delete (is_active) ile pasiflestirilir (CLAUDE.md 6.3).
Urun-varyant uretiminde ayni urun icin ayni deger kombinasyonu tekrar edemez.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError, NotFoundError
from app.models.product import Product
from app.models.variant import (
    ProductVariant,
    VariantAttribute,
    VariantAttributeValue,
)
from app.schemas.variant import (
    ProductVariantCreate,
    ProductVariantUpdate,
    VariantAttributeCreate,
    VariantAttributeUpdate,
    VariantValueCreate,
    VariantValueUpdate,
)


# --- Katalog: varyant tipi (attribute) -----------------------------------
async def list_attributes(db: AsyncSession, only_active: bool = False) -> list[VariantAttribute]:
    stmt = (
        select(VariantAttribute)
        .options(selectinload(VariantAttribute.values))
        .order_by(VariantAttribute.sort_order, VariantAttribute.name)
    )
    if only_active:
        stmt = stmt.where(VariantAttribute.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def get_attribute(db: AsyncSession, attribute_id: int) -> VariantAttribute:
    stmt = (
        select(VariantAttribute)
        .where(VariantAttribute.id == attribute_id)
        .options(selectinload(VariantAttribute.values))
    )
    attribute = (await db.execute(stmt)).scalar_one_or_none()
    if not attribute:
        raise NotFoundError("Varyant tipi bulunamadi.")
    return attribute


async def create_attribute(db: AsyncSession, data: VariantAttributeCreate) -> VariantAttribute:
    attribute = VariantAttribute(name=data.name.strip(), sort_order=data.sort_order)
    db.add(attribute)
    await db.commit()
    await db.refresh(attribute)
    return attribute


async def update_attribute(
    db: AsyncSession, attribute_id: int, data: VariantAttributeUpdate
) -> VariantAttribute:
    attribute = await get_attribute(db, attribute_id)
    attribute.name = data.name.strip()
    attribute.sort_order = data.sort_order
    attribute.is_active = data.is_active
    await db.commit()
    await db.refresh(attribute)
    return attribute


async def soft_delete_attribute(db: AsyncSession, attribute_id: int) -> None:
    attribute = await get_attribute(db, attribute_id)
    attribute.is_active = False
    await db.commit()


# --- Katalog: varyant degeri (value) -------------------------------------
async def get_value(db: AsyncSession, value_id: int) -> VariantAttributeValue:
    value = await db.get(VariantAttributeValue, value_id)
    if not value:
        raise NotFoundError("Varyant degeri bulunamadi.")
    return value


async def create_value(db: AsyncSession, data: VariantValueCreate) -> VariantAttributeValue:
    # Tipin var oldugunu dogrula.
    await get_attribute(db, data.attribute_id)
    value = VariantAttributeValue(
        attribute_id=data.attribute_id,
        value=data.value.strip(),
        sort_order=data.sort_order,
    )
    db.add(value)
    await db.commit()
    await db.refresh(value)
    return value


async def update_value(
    db: AsyncSession, value_id: int, data: VariantValueUpdate
) -> VariantAttributeValue:
    value = await get_value(db, value_id)
    value.value = data.value.strip()
    value.sort_order = data.sort_order
    value.is_active = data.is_active
    await db.commit()
    await db.refresh(value)
    return value


async def soft_delete_value(db: AsyncSession, value_id: int) -> None:
    value = await get_value(db, value_id)
    value.is_active = False
    await db.commit()


# --- Urun varyantlari (kombinasyon) --------------------------------------
async def list_for_product(db: AsyncSession, product_id: int) -> list[ProductVariant]:
    stmt = (
        select(ProductVariant)
        .where(ProductVariant.product_id == product_id)
        .order_by(ProductVariant.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_variant(db: AsyncSession, variant_id: int) -> ProductVariant:
    variant = await db.get(ProductVariant, variant_id)
    if not variant:
        raise NotFoundError("Varyant bulunamadi.")
    return variant


async def _load_values(db: AsyncSession, value_ids: list[int]) -> list[VariantAttributeValue]:
    """Verilen deger ID'lerini yukler; gecerli + aktif olduklarini ve her tipten en
    fazla bir deger secildigini dogrular."""
    unique_ids = list(dict.fromkeys(value_ids))  # sirayi koruyarak tekrarsiz
    stmt = select(VariantAttributeValue).where(VariantAttributeValue.id.in_(unique_ids))
    values = list((await db.execute(stmt)).scalars().all())
    if len(values) != len(unique_ids):
        raise AppError("Secilen varyant degerlerinden bazilari bulunamadi.")
    if any(not v.is_active for v in values):
        raise AppError("Pasif bir varyant degeri secilemez.")
    attribute_ids = [v.attribute_id for v in values]
    if len(set(attribute_ids)) != len(attribute_ids):
        raise AppError("Her varyant tipinden yalnizca bir deger secebilirsiniz.")
    return values


async def add_variant(
    db: AsyncSession, product_id: int, data: ProductVariantCreate
) -> ProductVariant:
    product = await db.get(Product, product_id)
    if not product:
        raise NotFoundError("Urun bulunamadi.")

    values = await _load_values(db, data.value_ids)
    new_combo = frozenset(v.id for v in values)

    # Ayni urun icin ayni (aktif) kombinasyon tekrar edemez.
    for existing in await list_for_product(db, product_id):
        if existing.is_active and frozenset(v.id for v in existing.values) == new_combo:
            raise AppError("Bu kombinasyon bu urunde zaten tanimli.")

    variant = ProductVariant(
        product_id=product_id,
        sku=(data.sku or None),
        stock=data.stock,
        price_diff=data.price_diff,
    )
    variant.values = values
    db.add(variant)
    await db.commit()
    await db.refresh(variant)
    return variant


async def update_variant(
    db: AsyncSession, variant_id: int, data: ProductVariantUpdate
) -> ProductVariant:
    """Stok/fiyat farki/SKU/aktiflik gunceller (kombinasyon degismez)."""
    variant = await get_variant(db, variant_id)
    variant.stock = data.stock
    variant.price_diff = data.price_diff
    variant.sku = data.sku or None
    variant.is_active = data.is_active
    await db.commit()
    await db.refresh(variant)
    return variant


async def soft_delete_variant(db: AsyncSession, variant_id: int) -> None:
    variant = await get_variant(db, variant_id)
    variant.is_active = False
    await db.commit()
