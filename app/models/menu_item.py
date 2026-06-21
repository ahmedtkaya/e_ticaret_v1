from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class MenuItem(Base, TimestampMixin, SoftDeleteMixin):
    """Header menu ogesi (Site Yonetimi > Header).

    Kategori CRUD'undan bagimsiz; admin menuyu elle kurar. Her oge bir kategoriye
    (link_type='category') veya statik sayfaya (link_type='page') baglanir.
    parent_id ile 2 seviye dropdown desteklenir; alt ogeler elle eklenir (kategori
    baglamak alt kategorileri otomatik getirmez). is_active ile gizlenir; storefront
    menusu menu_controller.get_public_menu ile uretilir (CLAUDE.md Bolum 3).
    """

    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    # "category" | "page" - hedef link_type'a gore category_id XOR page_id ile cozulur.
    link_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    page_id: Mapped[int | None] = mapped_column(
        ForeignKey("pages.id", ondelete="SET NULL")
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("menu_items.id", ondelete="CASCADE")
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["Category | None"] = relationship("Category")  # noqa: F821
    page: Mapped["Page | None"] = relationship("Page")  # noqa: F821
    parent: Mapped["MenuItem | None"] = relationship(
        "MenuItem", remote_side="MenuItem.id", back_populates="children"
    )
    children: Mapped[list["MenuItem"]] = relationship(
        "MenuItem",
        back_populates="parent",
        cascade="all, delete-orphan",
        passive_deletes=True,  # async'te flush sirasinda lazy-load yapma; silme DB/controller'da.
    )
