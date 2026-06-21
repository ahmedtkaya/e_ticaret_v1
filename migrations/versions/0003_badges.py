"""badges + product_badges tablolari (urun rozetleri)

Revision ID: 0003_badges
Revises: 0002_contact_messages
Create Date: 2026-06-20

Admin tanimli urun rozetleri (app/models/badge.py) ve urun<->rozet cok-cok
baglanti tablosu. Rozet/urun silininca product_badges satiri CASCADE ile
temizlenir. Tablolar Base.metadata create_all ciktisinin birebir karsiligidir.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_badges"
down_revision: Union[str, None] = "0002_contact_messages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "badges",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("bg_color", sa.String(length=7), server_default="#0d6efd", nullable=False),
        sa.Column("text_color", sa.String(length=7), server_default="#ffffff", nullable=False),
        sa.Column("icon", sa.String(length=40), nullable=True),
        sa.Column("position", sa.String(length=10), server_default="start", nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_badges_slug"), "badges", ["slug"], unique=True)

    op.create_table(
        "product_badges",
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("badge_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["badge_id"], ["badges.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("product_id", "badge_id"),
    )


def downgrade() -> None:
    op.drop_table("product_badges")
    op.drop_index(op.f("ix_badges_slug"), table_name="badges")
    op.drop_table("badges")
