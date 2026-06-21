from __future__ import annotations

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class Page(Base, TimestampMixin, SoftDeleteMixin):
    """Statik icerik sayfalari (Hakkimizda, Iletisim, Mesafeli Satis...).

    Admin > Site Yonetimi'nden metinleri duzenlenir; storefront footer'da
    'Kurumsal' altinda listelenir (is_active=True olanlar). slug ile
    /sayfa/{slug} altinda gosterilir (CLAUDE.md Bolum 6.3 soft delete).
    """

    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
