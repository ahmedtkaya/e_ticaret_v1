"""badges.image_url kolonu (rozet gorseli)

Revision ID: 0004_badge_image
Revises: 0003_badges
Create Date: 2026-06-20

Admin tarafindan yuklenen rozet gorseli (app/models/badge.py image_url). Doluysa
rozet renk/ikon yerine bu gorselle gosterilir. Gorseller '/static/uploads/badges/'
altinda saklanir; bu kolon yalnizca eristirilebilir URL'i tutar (nullable).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004_badge_image"
down_revision: Union[str, None] = "0003_badges"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("badges", sa.Column("image_url", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("badges", "image_url")
