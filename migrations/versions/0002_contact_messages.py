"""contact_messages tablosu (Iletisim formu gelen kutusu)

Revision ID: 0002_contact_messages
Revises: 0001_pages
Create Date: 2026-06-20

Storefront /iletisim formundan gelen ziyaretci talepleri (app/models/
contact_message.py). Admin > Iletisim gelen kutusunda listelenir. Tablo
create_all ciktisinin birebir karsiligidir. Iletisim sayfasi icerik ayarlari
(adres/harita/konu listesi) ayri tablo gerektirmez; mevcut 'settings'
tablosunda non-secret olarak saklanir.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_contact_messages"
down_revision: Union[str, None] = "0001_pages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "contact_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("surname", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "is_read",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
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


def downgrade() -> None:
    op.drop_table("contact_messages")
