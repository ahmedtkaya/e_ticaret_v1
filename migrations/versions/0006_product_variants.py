"""urun varyantlari (renk/olcu) + sepet/siparis varyant kolonlari

Revision ID: 0006_product_variants
Revises: 0005_menu_items
Create Date: 2026-06-21

Tam e-ticaret varyant modeli (app/models/variant.py):
  - variant_attributes        : merkezi tip katalogu (Renk, Olcu)
  - variant_attribute_values  : tipin degerleri (Kirmizi, M)
  - product_variants          : urunun kombinasyonu (kendi stok + fiyat farki)
  - product_variant_values    : kombinasyon <-> deger baglanti tablosu (M2M)
Ek olarak cart_items / order_items'a varyant kolonlari eklenir (hepsi nullable ->
varyantsiz mevcut urun/sepet/siparis aynen calisir). Tablo/kolonlar Base.metadata
create_all ciktisinin karsiligidir.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006_product_variants"
down_revision: Union[str, None] = "0005_menu_items"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    # --- variant_attributes ---
    op.create_table(
        "variant_attributes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
    )

    # --- variant_attribute_values ---
    op.create_table(
        "variant_attribute_values",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("attribute_id", sa.Integer(), nullable=False),
        sa.Column("value", sa.String(length=80), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attribute_id"], ["variant_attributes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_variant_attribute_values_attribute_id",
        "variant_attribute_values",
        ["attribute_id"],
    )

    # --- product_variants ---
    op.create_table(
        "product_variants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=True),
        sa.Column("stock", sa.Integer(), server_default="0", nullable=False),
        sa.Column("price_diff", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])

    # --- product_variant_values (M2M) ---
    op.create_table(
        "product_variant_values",
        sa.Column("product_variant_id", sa.Integer(), nullable=False),
        sa.Column("variant_attribute_value_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["product_variant_id"], ["product_variants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["variant_attribute_value_id"], ["variant_attribute_values.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("product_variant_id", "variant_attribute_value_id"),
    )

    # --- cart_items.variant_id ---
    op.add_column("cart_items", sa.Column("variant_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_cart_items_variant_id",
        "cart_items",
        "product_variants",
        ["variant_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # --- order_items.variant_id + variant_label ---
    op.add_column("order_items", sa.Column("variant_id", sa.Integer(), nullable=True))
    op.add_column("order_items", sa.Column("variant_label", sa.String(length=255), nullable=True))
    op.create_foreign_key(
        "fk_order_items_variant_id",
        "order_items",
        "product_variants",
        ["variant_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_order_items_variant_id", "order_items", type_="foreignkey")
    op.drop_column("order_items", "variant_label")
    op.drop_column("order_items", "variant_id")

    op.drop_constraint("fk_cart_items_variant_id", "cart_items", type_="foreignkey")
    op.drop_column("cart_items", "variant_id")

    op.drop_table("product_variant_values")
    op.drop_index("ix_product_variants_product_id", table_name="product_variants")
    op.drop_table("product_variants")
    op.drop_index(
        "ix_variant_attribute_values_attribute_id", table_name="variant_attribute_values"
    )
    op.drop_table("variant_attribute_values")
    op.drop_table("variant_attributes")
