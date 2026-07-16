"""Blog kategorisi: admin tanimli, blog yazilarini gruplar.

Ürün kategorisinden bagimsiz ayri bir tablodur (blog_categories). Soft delete
(is_active) ile pasiflestirilir (CLAUDE.md Bolum 6.3); pasif kategori magazada
gosterilmez.
"""
from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class BlogCategory(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "blog_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    posts: Mapped[list["BlogPost"]] = relationship(  # noqa: F821
        "BlogPost", back_populates="category"
    )
