"""pages tablosu (statik icerik sayfalari - Site Yonetimi)

Revision ID: 0001_pages
Revises:
Create Date: 2026-06-19

Footer 'Kurumsal' altindaki Hakkimizda / Iletisim / Mesafeli Satis Sozlesmesi
gibi statik sayfalarin metni icin (app/models/page.py). Tablo create_all
ciktisinin birebir karsiligidir.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_pages"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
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
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pages_slug", "pages", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_pages_slug", table_name="pages")
    op.drop_table("pages")
