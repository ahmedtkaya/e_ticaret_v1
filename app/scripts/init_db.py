"""Hizli baslangic: tum tablolari olusturur (Alembic'e alternatif, sadece dev).

Uretimde Alembic kullanin. Bu script Supabase'de tablolari dogrudan create_all
ile olusturur (migration gecmisi tutmaz).

    python -m app.scripts.init_db
"""
from __future__ import annotations

import asyncio

from app.core.database import SessionLocal, engine
from app.models import Base  # tum modelleri yukler


async def init() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Varsayilan icerik sayfalarini (Hakkimizda/Iletisim/Mesafeli Satis) olustur.
    from app.controllers import page_controller

    async with SessionLocal() as session:
        await page_controller.ensure_default_pages(session)

    await engine.dispose()
    print("Tum tablolar olusturuldu, varsayilan sayfalar eklendi.")


if __name__ == "__main__":
    asyncio.run(init())
