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
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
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

    order: Mapped["Order"] = relationship("Order", back_populates="payments")  # noqa: F821
