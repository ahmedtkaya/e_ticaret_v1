"""Test altyapisi: in-memory SQLite (async) + session fixture.

Modeller tasinabilir tiplerle yazildigi icin (JSONType, Enum) testler Postgres
gerektirmeden SQLite'ta calisir.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.models import Base


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        yield session

    await engine.dispose()


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch):
    # crypto modulu icin gecerli bir Fernet key garanti et.
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    monkeypatch.setattr("app.core.config.settings.ENCRYPTION_KEY", key, raising=False)
