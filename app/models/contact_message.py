from __future__ import annotations

from sqlalchemy import Boolean, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ContactMessage(Base, TimestampMixin):
    """Iletisim sayfasi formundan gelen ziyaretci talepleri.

    Storefront /iletisim formu doldurulunca kaydedilir; admin > Iletisim
    gelen kutusunda listelenir, okundu/sil islemleri yapilir. Mesajlar
    kalici (soft delete yok) — admin gerektiginde hard delete eder.
    Tasinabilir tiplerle yazilir (testler SQLite'ta kosar, CLAUDE.md Bolum 4).
    """

    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    surname: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    @property
    def full_name(self) -> str:
        return f"{self.name} {self.surname}".strip()
