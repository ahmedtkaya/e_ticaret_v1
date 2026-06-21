"""Alembic ortami (async).

DATABASE_URL ortam degiskeninden okunur (app.core.config.settings). Supabase'de
migration'lari Session Pooler / Direct baglanti (port 5432) ile calistirin.
"""
from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.core.config import settings
from app.core.database import build_connect_args, build_url

# Tum modelleri import et -> Base.metadata dolar (autogenerate icin sart).
from app.models import Base  # noqa: F401  (re-export tum modelleri yukler)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# .env'deki DATABASE_URL'i Alembic'e ver.
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    # async engine'i runtime ayarlariyla (SSL/pgbouncer) kur.
    from sqlalchemy.ext.asyncio import create_async_engine

    connectable = create_async_engine(
        build_url(),
        pool_pre_ping=True,
        connect_args=build_connect_args(),
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
