"""payments: order_id nullable + user_id + draft (odeme oncesi siparis taslagi)

Revision ID: 0009_payment_draft
Revises: 0008_blog
Create Date: 2026-07-27

Siparis artik odeme onaylanana kadar olusturulmaz (CLAUDE.md Bolum 5.1).
Odeme denemesi baslarken siparis icerigi `payments.draft` JSON snapshot'inda
tutulur ve `payments.order_id` NULL kalir; iyzico SUCCESS donunce Order
olusturulup bu kolona baglanir. `user_id`, taslagin sahibini bilmek
(terk edilmis denemeleri kullanici bazinda temizlemek) icin eklenir.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009_payment_draft"
down_revision: Union[str, None] = "0008_blog"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("payments", "order_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("payments", sa.Column("user_id", sa.Integer(), nullable=True))
    op.add_column(
        "payments",
        sa.Column("draft", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index("ix_payments_user_id", "payments", ["user_id"])
    op.create_foreign_key(
        "fk_payments_user_id_users",
        "payments",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # Geri alirken siparise baglanmamis (odenmemis) denemeler silinir; aksi
    # halde order_id NOT NULL kisiti saglanamaz.
    op.execute("DELETE FROM payments WHERE order_id IS NULL")
    op.drop_constraint("fk_payments_user_id_users", "payments", type_="foreignkey")
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_column("payments", "draft")
    op.drop_column("payments", "user_id")
    op.alter_column("payments", "order_id", existing_type=sa.Integer(), nullable=False)
