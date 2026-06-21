"""Urun rozetleri (badge): admin tanimli etiketler (Yeni, Cok Satan, vb.).

Rozet bir urune cok-cok (M2M) iliskiyle baglanir. Gorunum tamamen admin
tarafindan yonetilir: ad, arka plan/yazi rengi (hex), opsiyonel ikon ve
konum (sol-ust / sag-ust). Soft delete (is_active) ile pasiflestirilir
(CLAUDE.md Bolum 6.3); pasif rozet magazada gosterilmez.
"""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Integer, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin

# Urun <-> Rozet cok-cok baglanti tablosu. Rozet/urun silinince satir CASCADE
# ile temizlenir (yetim baglanti kalmaz).
product_badges = Table(
    "product_badges",
    Base.metadata,
    Column(
        "product_id",
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "badge_id",
        ForeignKey("badges.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Badge(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "badges"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    # Renkler hex (#RRGGBB). Sema katmaninda dogrulanir, sablonda inline stil olur.
    bg_color: Mapped[str] = mapped_column(String(7), default="#0d6efd", nullable=False)
    text_color: Mapped[str] = mapped_column(String(7), default="#ffffff", nullable=False)
    # Opsiyonel Bootstrap Icons sinifi, orn. "bi-star-fill".
    icon: Mapped[str | None] = mapped_column(String(40))
    # Opsiyonel rozet gorseli (admin tasarimi). Doluysa renkli etiket yerine
    # bu gorsel gosterilir. '/static/uploads/badges/...' biciminde URL.
    image_url: Mapped[str | None] = mapped_column(String(255))
    # Urun kartinda konum: "start" (sol-ust) veya "end" (sag-ust).
    position: Mapped[str] = mapped_column(String(10), default="start", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    products: Mapped[list["Product"]] = relationship(  # noqa: F821
        "Product", secondary=product_badges, back_populates="badges"
    )
