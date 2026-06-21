"""Urun varyantlari (renk, olcu vb.) -- tam e-ticaret modeli.

Mimari (CLAUDE.md Bolum 6):
- VariantAttribute      : merkezi katalog tipi ("Renk", "Olcu").
- VariantAttributeValue : bir tipin degeri ("Kirmizi", "M").
- ProductVariant        : bir urunun satin alinabilir kombinasyonu ("Kirmizi / M").
  Kendi stogu ve fiyat farki (price_diff) vardir. Efektif fiyat = product.price + price_diff.
- product_variant_values: kombinasyon <-> deger cok-cok baglanti tablosu.

Para alanlari Decimal/Numeric(12,2). Soft delete (is_active) ile pasiflestirilir.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin

# ProductVariant <-> VariantAttributeValue cok-cok baglanti tablosu.
# Bir kombinasyon, kullandigi her tipten bir degere baglanir (Renk=Kirmizi, Olcu=M).
product_variant_values = Table(
    "product_variant_values",
    Base.metadata,
    Column(
        "product_variant_id",
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "variant_attribute_value_id",
        ForeignKey("variant_attribute_values.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class VariantAttribute(Base, TimestampMixin, SoftDeleteMixin):
    """Varyant tipi (merkezi katalog): "Renk", "Olcu" vb."""

    __tablename__ = "variant_attributes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    values: Mapped[list["VariantAttributeValue"]] = relationship(
        "VariantAttributeValue",
        back_populates="attribute",
        cascade="all, delete-orphan",
        order_by="VariantAttributeValue.sort_order",
    )


class VariantAttributeValue(Base, TimestampMixin, SoftDeleteMixin):
    """Bir varyant tipinin degeri: "Kirmizi", "M" vb."""

    __tablename__ = "variant_attribute_values"

    id: Mapped[int] = mapped_column(primary_key=True)
    attribute_id: Mapped[int] = mapped_column(
        ForeignKey("variant_attributes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    value: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # attribute selectin -> value yuklenince tipi de gelir; label() ve magaza
    # gosteriminde async lazy-load hatasini onler.
    attribute: Mapped["VariantAttribute"] = relationship(
        "VariantAttribute", back_populates="values", lazy="selectin"
    )


class ProductVariant(Base, TimestampMixin, SoftDeleteMixin):
    """Bir urunun satin alinabilir varyant kombinasyonu (kendi stok + fiyat farki)."""

    __tablename__ = "product_variants"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str | None] = mapped_column(String(64))
    stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Temel urun fiyatina eklenen fark (negatif olabilir). Efektif = product.price + price_diff.
    price_diff: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), nullable=False
    )

    product: Mapped["Product"] = relationship(  # noqa: F821
        "Product", back_populates="variants"
    )
    values: Mapped[list["VariantAttributeValue"]] = relationship(
        "VariantAttributeValue",
        secondary=product_variant_values,
        lazy="selectin",
        order_by="VariantAttributeValue.sort_order",
    )

    @property
    def label(self) -> str:
        """Degerlerinden okunabilir etiket: "Renk: Kirmizi, Olcu: M"."""
        parts = []
        for v in sorted(
            self.values,
            key=lambda x: (
                x.attribute.sort_order if x.attribute else 0,
                x.sort_order,
            ),
        ):
            attr_name = v.attribute.name if v.attribute else ""
            parts.append(f"{attr_name}: {v.value}" if attr_name else v.value)
        return ", ".join(parts)
