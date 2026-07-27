from __future__ import annotations

import enum
from decimal import Decimal

from sqlalchemy import Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONType, TimestampMixin


class PaymentStatus(str, enum.Enum):
    initialized = "initialized"
    success = "success"
    failure = "failure"
    refunded = "refunded"


class Payment(Base, TimestampMixin):
    """Odeme denemesi. Siparis odeme ONAYLANANA kadar olusturulmaz.

    Bu yuzden `order_id` baslangicta NULL'dur ve siparis icerigi `draft` (JSON
    snapshot) icinde tasinir; iyzico SUCCESS donunce Order olusturulup buraya
    baglanir (CLAUDE.md Bolum 5.1).
    """

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Odeme basarili olana kadar NULL -> odenmemis siparis DB'ye yazilmaz.
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Odeme oncesi siparis anlik goruntusu (kalemler, adres, tutarlar).
    draft: Mapped[dict | None] = mapped_column(JSONType)
    provider: Mapped[str] = mapped_column(String(32), default="iyzico", nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    token: Mapped[str | None] = mapped_column(String(255), index=True)  # CF token
    iyzico_payment_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"),
        default=PaymentStatus.initialized,
        nullable=False,
    )
    paid_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    raw_response: Mapped[dict | None] = mapped_column(JSONType)  # denetim icin ham yanit

    order: Mapped["Order | None"] = relationship("Order", back_populates="payments")  # noqa: F821
