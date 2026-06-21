from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Setting(Base, TimestampMixin):
    """Key vault + genel ayarlar.

    is_secret=true olan degerler Fernet ile sifreli tutulur (value_encrypted),
    UI'da maskelenir. Ornek key'ler: iyzico_api_key, iyzico_secret_key,
    iyzico_base_url, iyzico_callback_url (CLAUDE.md Bolum 4 + 7.1).
    """

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    value_encrypted: Mapped[str | None] = mapped_column(Text)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
