"""products: SEO alanlari (baslik, aciklama, anahtar kelime, canonical, JSON-LD)

Revision ID: 0010_product_seo
Revises: 0009_payment_draft
Create Date: 2026-07-28

Admin > urun formundaki "SEO Ayarlari" karti icin. Hepsi opsiyonel (nullable);
bos birakilan alanlarda magaza urun adi/aciklamasindan turetilen varsayilanlari
kullanir (Product.meta_title / meta_description).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0010_product_seo"
down_revision: Union[str, None] = "0009_payment_draft"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("products", sa.Column("seo_title", sa.String(length=255), nullable=True))
    op.add_column("products", sa.Column("seo_description", sa.String(length=500), nullable=True))
    op.add_column("products", sa.Column("seo_keywords", sa.String(length=500), nullable=True))
    op.add_column("products", sa.Column("canonical_url", sa.String(length=500), nullable=True))
    op.add_column("products", sa.Column("structured_data", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "structured_data")
    op.drop_column("products", "canonical_url")
    op.drop_column("products", "seo_keywords")
    op.drop_column("products", "seo_description")
    op.drop_column("products", "seo_title")
