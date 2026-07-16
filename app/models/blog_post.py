"""Blog yazisi: baslik, govde (sanitize edilmis HTML), kapak gorseli, kategori.

Kapak icin ayri gorsel tablosu yerine tek `cover_image` kolonu yeterli (badge
modelindeki basit yaklasim). Govde admin panelindeki zengin metin editorunden
gelir; kaydetmeden once sunucuda sanitize edilir (blog_controller._sanitize_html),
bu yuzden storefront'ta guvenle render edilir. Soft delete (is_active) ile
pasiflestirilir (CLAUDE.md Bolum 6.3); pasif yazi magazada gosterilmez.
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class BlogPost(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "blog_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(280), unique=True, index=True, nullable=False)
    # Sanitize edilmis HTML (zengin metin editoru ciktisi).
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Opsiyonel kisa ozet (liste kartlarinda gosterilir).
    excerpt: Mapped[str | None] = mapped_column(String(500))
    # '/static/uploads/blog/...' biciminde kapak gorseli URL'i.
    cover_image: Mapped[str | None] = mapped_column(String(500))
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("blog_categories.id", ondelete="SET NULL")
    )

    category: Mapped["BlogCategory | None"] = relationship(  # noqa: F821
        "BlogCategory", back_populates="posts"
    )
