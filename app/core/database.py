"""Async veritabani kurulumu (SQLAlchemy 2.0 + asyncpg).

Supabase notlari:
- Transaction Pooler (pgbouncer, port 6543) kullaniliyorsa asyncpg'nin
  prepared statement cache'i KAPATILMALI (DB_USE_PGBOUNCER=true). Aksi halde
  "prepared statement already exists" hatalari olusur.
- Supabase SSL ister; DB_SSL_REQUIRE=true ile asyncpg'ye SSL context verilir.
- Alembic migration'lari Session Pooler / Direct baglanti (port 5432) ile
  calistirilmali (bkz. .env.example).
"""
from __future__ import annotations

import ssl
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings


def build_connect_args() -> dict[str, Any]:
    """asyncpg surucusune verilecek baglanti argumanlari (SSL / pgbouncer)."""
    connect_args: dict[str, Any] = {}

    if settings.DB_SSL_REQUIRE:
        if settings.DB_SSL_VERIFY:
            # certifi CA paketini kullan (macOS/Homebrew Python'da sistem kok
            # sertifikalari eksik olabilir -> "self-signed certificate" hatasi).
            try:
                import certifi

                ctx = ssl.create_default_context(cafile=certifi.where())
            except ModuleNotFoundError:
                ctx = ssl.create_default_context()
        else:
            # Supabase pooler: sifreli ama sertifika dogrulamasiz baglanti.
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        connect_args["ssl"] = ctx

    if settings.DB_USE_PGBOUNCER:
        # Supabase Transaction Pooler (pgbouncer). asyncpg + SQLAlchemy prepared
        # statement'lari havuzlanan baglantilarda cakisir; tum cache'leri kapat
        # ve her statement'a benzersiz isim ver.
        import uuid

        connect_args["statement_cache_size"] = 0  # asyncpg.connect arg
        # Asagidakiler SQLAlchemy asyncpg dialekti tarafindan tuketilir:
        connect_args["prepared_statement_cache_size"] = 0
        connect_args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid.uuid4()}__"

    return connect_args


def build_url() -> Any:
    """DATABASE_URL'i SQLAlchemy URL nesnesine cevirir.

    Supabase panelinden kopyalanan duz "postgresql://" URL'leri asyncpg
    surucusune normalize edilir (aksi halde SQLAlchemy sync psycopg2 arar).
    pgbouncer prepared-statement ayarlari build_connect_args() icinde verilir.
    """
    url = make_url(settings.DATABASE_URL)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+asyncpg")
    return url


def build_engine_kwargs() -> dict[str, Any]:
    return {
        "echo": settings.DB_ECHO,
        "pool_pre_ping": True,
        "connect_args": build_connect_args(),
    }


engine = create_async_engine(build_url(), **build_engine_kwargs())

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI Depends: istek basina bir async session verir."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
