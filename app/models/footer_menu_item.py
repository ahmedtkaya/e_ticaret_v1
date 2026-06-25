from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, SoftDeleteMixin, TimestampMixin


class FooterMenuItem(Base, TimestampMixin, SoftDeleteMixin):
    """Footer menu ogesi (Site Yonetimi > Footer).

    2 seviye: ust seviye = sutun basligi (link_type='heading', hedef yok),
    alt ogeler = linkler (link_type='page' veya 'category'). Header MenuItem'dan
    ayridir: footer basliklari tiklanabilir link degil ve harici URL yoktur.
    is_active ile gizlenir; storefront footer'i footer_menu_controller.
    get_public_footer ile uretilir (CLAUDE.md Bolum 3). Sunum config'i oldugundan
    hard delete edilir (Bolum 6.3 soft-delete kurali urun/kategori icindir).
    """

    __tablename__ = "footer_menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    # "heading" (sutun basligi) | "category" | "page" - heading hedefsizdir;
    # category/page ise category_id XOR page_id ile cozulur.
    link_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    page_id: Mapped[int | None] = mapped_column(
        ForeignKey("pages.id", ondelete="SET NULL")
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("footer_menu_items.id", ondelete="CASCADE")
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["Category | None"] = relationship("Category")  # noqa: F821
    page: Mapped["Page | None"] = relationship("Page")  # noqa: F821
    parent: Mapped["FooterMenuItem | None"] = relationship(
        "FooterMenuItem", remote_side="FooterMenuItem.id", back_populates="children"
    )
    children: Mapped[list["FooterMenuItem"]] = relationship(
        "FooterMenuItem",
        back_populates="parent",
        cascade="all, delete-orphan",
        passive_deletes=True,  # async'te flush sirasinda lazy-load yapma; silme DB/controller'da.
    )
