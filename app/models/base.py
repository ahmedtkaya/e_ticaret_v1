"""SQLAlchemy 2.0 Declarative Base + ortak mixin'ler.

Tum tablolarda id (PK), created_at, updated_at bulunur (TimestampMixin).
Urun/kategori gibi varliklarda hard delete yerine soft delete (SoftDeleteMixin).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Postgres'te JSONB, diger DB'lerde (test SQLite) JSON. Tasinabilir tip.
JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SoftDeleteMixin:
    """is_active=false -> soft delete (CLAUDE.md Bolum 6.3)."""

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
