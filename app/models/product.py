from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class Product(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(280), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # Para -> Decimal (asla float). KDV dahil baz fiyat.
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    sku: Mapped[str | None] = mapped_column(String(64))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # --- SEO alanlari (admin > urun formu) -------------------------------
    # Hepsi opsiyonel; bos birakilirsa magazada urun adi/aciklamasindan
    # turetilen varsayilanlar kullanilir (bkz. seo_* property'leri).
    seo_title: Mapped[str | None] = mapped_column(String(255))
    seo_description: Mapped[str | None] = mapped_column(String(500))
    # Virgulle ayrilmis anahtar kelimeler ("kelime1, kelime2").
    seo_keywords: Mapped[str | None] = mapped_column(String(500))
    # Tekrarlanan icerik icin ana URL (rel="canonical").
    canonical_url: Mapped[str | None] = mapped_column(String(500))
    # Schema.org JSON-LD. Metin olarak saklanir; gecerli JSON oldugu
    # ProductCreate/ProductUpdate seviyesinde dogrulanir (Bolum 7.3).
    structured_data: Mapped[str | None] = mapped_column(Text)

    category: Mapped["Category | None"] = relationship(  # noqa: F821
        "Category", back_populates="products"
    )
    images: Mapped[list["ProductImage"]] = relationship(  # noqa: F821
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductImage.sort_order",
    )
    # Rozetler magazada her urun listesinde/detayinda gosterilir; her sorguda
    # selectinload tekrarlamamak icin iliski seviyesinde eager (lazy="selectin").
    badges: Mapped[list["Badge"]] = relationship(  # noqa: F821
        "Badge",
        secondary="product_badges",
        back_populates="products",
        lazy="selectin",
        order_by="Badge.sort_order",
    )
    # Varyant kombinasyonlari (renk/olcu). Varyantsiz urunlerde bos kalir.
    variants: Mapped[list["ProductVariant"]] = relationship(  # noqa: F821
        "ProductVariant",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductVariant.id",
    )

    # --- SEO turetilmis degerler (magaza tarafi) --------------------------
    @property
    def meta_title(self) -> str:
        """Sayfa basligi: SEO basligi doluysa o, degilse urun adi."""
        return (self.seo_title or "").strip() or self.name

    @property
    def meta_description(self) -> str:
        """Meta aciklama: SEO aciklamasi doluysa o, degilse aciklamadan 160 karakter."""
        value = (self.seo_description or "").strip()
        if value:
            return value[:160]
        return (self.description or self.name)[:160]

    @property
    def active_variants(self) -> list["ProductVariant"]:  # noqa: F821
        return [v for v in self.variants if v.is_active]

    @property
    def has_variants(self) -> bool:
        return bool(self.active_variants)

    @property
    def primary_image(self) -> "ProductImage | None":  # noqa: F821
        for img in self.images:
            if img.is_primary:
                return img
        return self.images[0] if self.images else None
