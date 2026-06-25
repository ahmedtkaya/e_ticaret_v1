"""footer_menu_items tablosu (Footer menusu - Site Yonetimi)

Revision ID: 0007_footer_menu_items
Revises: 0006_product_variants
Create Date: 2026-06-25

Admin tanimli footer menu ogeleri (app/models/footer_menu_item.py). Ust seviye
oge = sutun basligi (link_type='heading'); alt ogeler bir kategoriye veya statik
sayfaya baglanir; parent_id ile 2 seviye. Kategori/sayfa silinince ilgili FK
SET NULL; sutun basligi silinince alt ogeler CASCADE ile temizlenir. Tablo
Base.metadata create_all ciktisinin karsiligidir (header menu_items ile ayni
sema; harici URL kolonu yoktur).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007_footer_menu_items"
down_revision: Union[str, None] = "0006_product_variants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "footer_menu_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("link_type", sa.String(length=20), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("page_id", sa.Integer(), nullable=True),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["page_id"], ["pages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["footer_menu_items.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("footer_menu_items")
